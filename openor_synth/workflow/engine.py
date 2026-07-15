from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from openor_synth.hashing import sha256_json
from openor_synth.storage.jobs import CandidateRecord, JobStore


@dataclass(frozen=True)
class StageResult:
    next_state: str
    artifact_hash: str | None = None


@dataclass(frozen=True)
class WorkflowStage:
    name: str
    accepted_states: tuple[str, ...]
    success_state: str
    handler: Callable[[CandidateRecord], StageResult]


class RetryableStageError(RuntimeError):
    error_code = "RETRYABLE_STAGE_ERROR"


class QuarantineStageError(RuntimeError):
    def __init__(self, error_code: str, artifact_hash: str | None = None) -> None:
        super().__init__(error_code)
        self.error_code = error_code
        self.artifact_hash = artifact_hash


class WorkflowEngine:
    def __init__(self, store: JobStore, config_hash: str, code_revision: str = "workspace") -> None:
        self.store = store
        self.config_hash = config_hash
        self.code_revision = code_revision

    def run(self, candidate_id: str, stages: tuple[WorkflowStage, ...]) -> CandidateRecord:
        for stage in stages:
            candidate = self.store.get_candidate(candidate_id)
            if candidate.state in {"ACCEPTED", "REJECTED", "QUARANTINED"}:
                return candidate
            if candidate.state not in stage.accepted_states:
                continue
            key = sha256_json({"stage": stage.name, "candidate_input": candidate.input_hash, "config": self.config_hash, "revision": self.code_revision})
            if not self.store.start_stage(candidate_id, stage.name, key):
                previous = self.store.get_stage_attempt(key)
                if previous is not None and previous.status == "SUCCEEDED":
                    self.store.set_state(candidate_id, stage.success_state)
                    continue
                return self.store.get_candidate(candidate_id)
            try:
                result = stage.handler(candidate)
            except RetryableStageError as error:
                self.store.finish_stage(key, "RETRYABLE_ERROR", error_code=error.error_code)
                self.store.set_state(candidate_id, candidate.state, error.error_code, increment_retry=True)
                return self.store.get_candidate(candidate_id)
            except QuarantineStageError as error:
                self.store.finish_stage(key, "QUARANTINED", artifact_hash=error.artifact_hash, error_code=error.error_code)
                self.store.set_state(candidate_id, "QUARANTINED", error.error_code)
                return self.store.get_candidate(candidate_id)
            except Exception as error:
                self.store.finish_stage(key, "FAILED", error_code=type(error).__name__)
                self.store.set_state(candidate_id, "QUARANTINED", type(error).__name__)
                return self.store.get_candidate(candidate_id)
            self.store.finish_stage(key, "SUCCEEDED", artifact_hash=result.artifact_hash)
            self.store.set_state(candidate_id, result.next_state)
        return self.store.get_candidate(candidate_id)
