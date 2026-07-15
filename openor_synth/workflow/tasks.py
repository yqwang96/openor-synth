from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from openor_synth.config import AppConfig
from openor_synth.ir import InstanceIR, lint_ir
from openor_synth.llm import OpenAICompatibleClient, SchemaRetriesExhausted
from openor_synth.render import Reconstructor, RenderedProblem, Renderer, verify_roundtrip
from openor_synth.solvers.verify import solve, verify_dual_solver
from openor_synth.storage import ArtifactStore, JobStore
from openor_synth.storage.jobs import CandidateRecord
from openor_synth.workflow.engine import QuarantineStageError, StageResult, WorkflowStage


class PipelineTasks:
    def __init__(self, config: AppConfig, store: JobStore | None = None, client_factory: Callable | None = None) -> None:
        self.config = config
        self.store = store
        self.artifacts = ArtifactStore(config.run.artifact_root)
        self.renderer: Renderer | None = None
        self.reconstructor: Reconstructor | None = None
        if config.models is not None:
            factory = client_factory or (lambda model, cache: OpenAICompatibleClient(model, cache))
            cache_root = Path(config.run.artifact_root) / "llm_cache"
            self.renderer = Renderer(factory(config.models.renderer, cache_root / "renderer"))
            self.reconstructor = Reconstructor(factory(config.models.reconstructor, cache_root / "reconstructor"))

    def stages(self) -> tuple[WorkflowStage, ...]:
        stages = [
            WorkflowStage("ir_validate", ("INSTANCE_BUILT",), "IR_VALIDATED", self.validate_ir),
            WorkflowStage("primary_solve", ("IR_VALIDATED",), "PRIMARY_SOLVED", self.primary_solve),
            WorkflowStage("cross_solver_verify", ("PRIMARY_SOLVED",), "CROSS_SOLVER_VERIFIED", self.cross_verify),
        ]
        if self.renderer is not None and self.reconstructor is not None:
            stages.extend(
                [
                    WorkflowStage("text_render", ("CROSS_SOLVER_VERIFIED",), "TEXT_RENDERED", self.render_text),
                    WorkflowStage("roundtrip_verify", ("TEXT_RENDERED",), "ROUNDTRIP_VERIFIED", self.verify_roundtrip),
                    WorkflowStage("quality_gate", ("ROUNDTRIP_VERIFIED",), "ACCEPTED", self.quality_gate),
                ]
            )
        return tuple(stages)

    def validate_ir(self, candidate: CandidateRecord) -> StageResult:
        ir = self._load_ir(candidate)
        issues = [issue.to_dict() for issue in lint_ir(ir)]
        artifact_hash = self._put({"stage": "ir_validate", "problem_id": ir.problem_id, "issues": issues})
        return StageResult("REJECTED" if issues else "IR_VALIDATED", artifact_hash)

    def primary_solve(self, candidate: CandidateRecord) -> StageResult:
        ir = self._load_ir(candidate)
        certificate = solve(ir, backend=self.config.solvers.primary.backend, timeout_seconds=self.config.solvers.primary.timeout_seconds)
        artifact_hash = self._put({"stage": "primary_solve", "certificate": certificate.to_dict()})
        return StageResult("PRIMARY_SOLVED" if certificate.status == "OPTIMAL" else "REJECTED", artifact_hash)

    def cross_verify(self, candidate: CandidateRecord) -> StageResult:
        ir = self._load_ir(candidate)
        accepted, certificates = verify_dual_solver(
            ir,
            primary=self.config.solvers.primary.backend,
            secondary=self.config.solvers.secondary.backend,
            timeout_seconds=self.config.solvers.primary.timeout_seconds,
            absolute_tolerance=self.config.solvers.tolerances.absolute,
            relative_tolerance=self.config.solvers.tolerances.relative,
            integrality_tolerance=self.config.solvers.tolerances.integrality,
        )
        artifact_hash = self._put({"stage": "cross_solver_verify", "accepted": accepted, "certificates": [certificate.to_dict() for certificate in certificates]})
        return StageResult("CROSS_SOLVER_VERIFIED" if accepted else "REJECTED", artifact_hash)

    def render_text(self, candidate: CandidateRecord) -> StageResult:
        assert self.renderer is not None
        try:
            result = self.renderer.render_with_audit(self._load_ir(candidate), "prose", self.config.generation.max_schema_repairs)
        except SchemaRetriesExhausted as error:
            artifact_hash = self._put({"stage": "text_render", "error": str(error), "completions": [item.to_dict() for item in error.completions]})
            raise QuarantineStageError("LLM_SCHEMA_RETRIES_EXHAUSTED", artifact_hash) from error
        rendered = result.value
        if not isinstance(rendered, RenderedProblem):
            raise QuarantineStageError("RENDERER_SCHEMA_TYPE_MISMATCH")
        return StageResult("TEXT_RENDERED", self._put({"stage": "text_render", "rendered": rendered.model_dump(mode="json"), "completions": [item.to_dict() for item in result.completions], "schema_repairs": result.schema_repairs}))

    def verify_roundtrip(self, candidate: CandidateRecord) -> StageResult:
        assert self.reconstructor is not None
        rendered_artifact = self._load_stage_artifact(candidate.candidate_id, "text_render")
        try:
            result = self.reconstructor.reconstruct_with_audit(rendered_artifact["rendered"]["text"], self.config.generation.max_schema_repairs)
        except SchemaRetriesExhausted as error:
            artifact_hash = self._put({"stage": "roundtrip_verify", "error": str(error), "completions": [item.to_dict() for item in error.completions]})
            raise QuarantineStageError("LLM_SCHEMA_RETRIES_EXHAUSTED", artifact_hash) from error
        reconstructed = result.value.as_ir()
        report = verify_roundtrip(self._load_ir(candidate), reconstructed)
        artifact_hash = self._put({"stage": "roundtrip_verify", "reconstructed_ir": reconstructed.model_dump(mode="json"), "report": report.model_dump(mode="json"), "completions": [item.to_dict() for item in result.completions], "schema_repairs": result.schema_repairs})
        return StageResult("ROUNDTRIP_VERIFIED" if report.passed else "QUARANTINED", artifact_hash)

    def quality_gate(self, candidate: CandidateRecord) -> StageResult:
        return StageResult("ACCEPTED", self._put({"stage": "quality_gate", "candidate_id": candidate.candidate_id, "accepted": True}))

    def submit(self, record: dict) -> tuple[str, str, str]:
        ir = InstanceIR.model_validate(record.get("ir") or record["repaired_ir"])
        payload = {"record_id": record["record_id"], "lineage_id": record["lineage_id"], "ir": ir.model_dump(mode="json")}
        return record["record_id"], record["lineage_id"], self._put(payload)

    def _load_ir(self, candidate: CandidateRecord) -> InstanceIR:
        if not candidate.input_hash:
            raise ValueError("candidate has no input artifact hash")
        path = Path(self.config.run.artifact_root) / candidate.input_hash[:2] / candidate.input_hash / "payload.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        return InstanceIR.model_validate(payload["ir"])

    def _load_stage_artifact(self, candidate_id: str, stage: str) -> dict:
        if self.store is None:
            raise RuntimeError("stage artifact lookup requires a task-bound JobStore")
        attempt = self.store.get_candidate_stage(candidate_id, stage)
        if not attempt.artifact_hash:
            raise RuntimeError(f"stage has no artifact: {stage}")
        path = Path(self.config.run.artifact_root) / attempt.artifact_hash[:2] / attempt.artifact_hash / "payload.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def _put(self, payload: dict) -> str:
        artifact_hash, _ = self.artifacts.put_bytes((json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"), ".json")
        return artifact_hash
