from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from random import Random

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.config import load_config
from openor_synth.solvers.verify import verify_dual_solver
from openor_synth.storage import ArtifactStore, JobStore
from openor_synth.templates import default_registry, instantiate
from openor_synth.workflow import expand


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or resume an OpenOR-Synth generation run.")
    parser.add_argument("--config", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--instances-per-family", type=int, default=5)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    config = load_config(args.config)
    if args.instances_per_family <= 0:
        parser.error("--instances-per-family must be positive")
    registry = default_registry()
    unknown_families = sorted(set(config.generation.families) - set(registry.domains()))
    if unknown_families:
        parser.error(f"unimplemented template families: {', '.join(unknown_families)}")
    estimate = {
        "run_id": args.run_id,
        "config_hash": config.config_hash,
        "families": config.generation.families,
        "views_per_instance": config.generation.views_per_instance,
        "instances_per_family": args.instances_per_family,
        "max_candidate_count": len(config.generation.families)
        * args.instances_per_family
        * (1 + len(config.mutations.parameter_operators) + len(config.mutations.structural_operators) + len(config.mutations.negative_operators)),
        "dry_run": args.dry_run,
    }
    print(json.dumps(estimate, ensure_ascii=False, sort_keys=True))
    if args.dry_run:
        return
    store = JobStore(config.run.state_db)
    artifacts = ArtifactStore(config.run.artifact_root)
    run_dir = Path("runs") / "generation" / args.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    rng = Random(config.run.seed)
    generated: list[dict] = []
    try:
        for family in config.generation.families:
            template = registry.get(family)
            for index in range(args.instances_per_family):
                difficulty = tuple(sorted(config.generation.difficulty_quota))[index % len(config.generation.difficulty_quota)]
                bundle = instantiate(template, rng, difficulty)
                accepted, certificates = verify_dual_solver(
                    bundle.ir,
                    primary=config.solvers.primary.backend,
                    secondary=config.solvers.secondary.backend,
                    timeout_seconds=config.solvers.primary.timeout_seconds,
                    absolute_tolerance=config.solvers.tolerances.absolute,
                    relative_tolerance=config.solvers.tolerances.relative,
                    integrality_tolerance=config.solvers.tolerances.integrality,
                )
                payload = {
                    "record_id": bundle.ir.problem_id,
                    "problem_id": bundle.ir.problem_id,
                    "lineage_id": bundle.ir.lineage_id,
                    "difficulty": difficulty,
                    "accepted": accepted,
                    "state": "ACCEPTED" if accepted else "REJECTED",
                    "ir": bundle.ir.model_dump(mode="json"),
                    "solver_certificates": [certificate.to_dict() for certificate in certificates],
                }
                artifact_hash, artifact_path = artifacts.put_bytes(
                    (json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"), ".json"
                )
                store.register_candidate(bundle.ir.problem_id, bundle.ir.lineage_id, config.config_hash)
                store.set_state(bundle.ir.problem_id, payload["state"])
                generated.append({"record_id": bundle.ir.problem_id, "problem_id": bundle.ir.problem_id, "accepted": accepted, "state": payload["state"], "artifact_hash": artifact_hash, "artifact_path": str(artifact_path.resolve())})
                for expansion in expand(
                    bundle.ir,
                    parameter_operators=config.mutations.parameter_operators,
                    structural_operators=config.mutations.structural_operators,
                    negative_operators=config.mutations.negative_operators,
                ):
                    mutation = expansion.mutation
                    record_id = f"{bundle.ir.problem_id}__{expansion.kind}__{mutation.operator}"
                    if expansion.kind == "positive":
                        mutation_accepted, mutation_certificates = verify_dual_solver(
                            expansion.child,
                            primary=config.solvers.primary.backend,
                            secondary=config.solvers.secondary.backend,
                            timeout_seconds=config.solvers.primary.timeout_seconds,
                            absolute_tolerance=config.solvers.tolerances.absolute,
                            relative_tolerance=config.solvers.tolerances.relative,
                            integrality_tolerance=config.solvers.tolerances.integrality,
                        )
                        mutation_payload = {
                            "record_id": record_id,
                            "problem_id": expansion.child.problem_id,
                            "lineage_id": bundle.ir.lineage_id,
                            "task_type": "nl_to_ir",
                            "accepted": mutation_accepted,
                            "state": "ACCEPTED" if mutation_accepted else "REJECTED",
                            "ir": expansion.child.model_dump(mode="json"),
                            "mutation": {
                                "operator": mutation.operator,
                                "operator_version": mutation.operator_version,
                                "expected_relation": mutation.expected_relation,
                                "changed_paths": mutation.changed_paths,
                                "rationale": mutation.rationale,
                            },
                            "solver_certificates": [certificate.to_dict() for certificate in mutation_certificates],
                        }
                    else:
                        repaired_accepted, repair_certificates = verify_dual_solver(
                            mutation.repaired_ir,
                            primary=config.solvers.primary.backend,
                            secondary=config.solvers.secondary.backend,
                            timeout_seconds=config.solvers.primary.timeout_seconds,
                            absolute_tolerance=config.solvers.tolerances.absolute,
                            relative_tolerance=config.solvers.tolerances.relative,
                            integrality_tolerance=config.solvers.tolerances.integrality,
                        )
                        mutation_payload = {
                            "record_id": record_id,
                            "problem_id": bundle.ir.problem_id,
                            "lineage_id": bundle.ir.lineage_id,
                            "task_type": "diagnose_and_repair",
                            "accepted": repaired_accepted,
                            "state": "ACCEPTED" if repaired_accepted else "QUARANTINED",
                            "corrupted_ir": expansion.child.model_dump(mode="json"),
                            "repaired_ir": mutation.repaired_ir.model_dump(mode="json"),
                            "corruption": {
                                "operator": mutation.operator,
                                "operator_version": mutation.operator_version,
                                "changed_paths": mutation.changed_paths,
                                "expected_diagnosis_labels": mutation.expected_diagnosis_labels,
                            },
                            "repair_patch": mutation.repair_patch,
                            "repair_solver_certificates": [certificate.to_dict() for certificate in repair_certificates],
                        }
                    mutation_hash, mutation_path = artifacts.put_bytes(
                        (json.dumps(mutation_payload, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"), ".json"
                    )
                    store.register_candidate(record_id, bundle.ir.lineage_id, config.config_hash)
                    store.set_state(record_id, mutation_payload["state"])
                    generated.append(
                        {
                            "problem_id": mutation_payload["problem_id"],
                            "record_id": record_id,
                            "accepted": mutation_payload["accepted"],
                            "state": mutation_payload["state"],
                            "artifact_hash": mutation_hash,
                            "artifact_path": str(mutation_path.resolve()),
                        }
                    )
    finally:
        store.close()
    (run_dir / "manifest.jsonl").write_text(
        "".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in generated), encoding="utf-8"
    )
    print(json.dumps({"run_id": args.run_id, "generated": generated}, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
