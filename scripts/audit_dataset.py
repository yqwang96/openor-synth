from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.curation import audit_splits


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit split leakage and verification flags.")
    parser.add_argument("--dataset-dir", required=True)
    parser.add_argument("--require-dual-solver", action="store_true")
    args = parser.parse_args()
    root = Path(args.dataset_dir)
    splits = {name: [json.loads(line) for line in (root / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if line] for name in ("train", "validation", "heldout")}
    audit = audit_splits(splits)
    unaccepted = [record["record_id"] for records in splits.values() for record in records if record.get("accepted") is not True]
    missing_dual_solver = []
    if args.require_dual_solver:
        for records in splits.values():
            for record in records:
                certificates = record.get("solver_certificates") or record.get("repair_solver_certificates") or []
                if len(certificates) != 2 or any(certificate.get("status") != "OPTIMAL" for certificate in certificates):
                    missing_dual_solver.append(record["record_id"])
    audit["unaccepted_record_ids"] = unaccepted
    audit["missing_dual_solver_record_ids"] = missing_dual_solver
    print(json.dumps(audit, ensure_ascii=False, sort_keys=True))
    if any(values["template_overlap"] or values["lineage_overlap"] for values in audit["overlaps"].values()) or unaccepted or missing_dual_solver:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
