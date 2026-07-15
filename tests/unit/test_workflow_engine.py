from openor_synth.storage import JobStore
from openor_synth.workflow import RetryableStageError, StageResult, WorkflowEngine, WorkflowStage


def test_engine_is_idempotent_and_records_stage_attempt(tmp_path):
    store = JobStore(tmp_path / "state.sqlite")
    store.register_candidate("candidate", "lineage", "config", input_hash="input")
    calls = []

    def build(candidate):
        calls.append(candidate.candidate_id)
        return StageResult("IR_VALIDATED", "artifact")

    engine = WorkflowEngine(store, "config", "revision")
    stage = WorkflowStage("validate", ("SEED_REGISTERED",), "IR_VALIDATED", build)
    assert engine.run("candidate", (stage,)).state == "IR_VALIDATED"
    assert engine.run("candidate", (stage,)).state == "IR_VALIDATED"
    assert calls == ["candidate"]
    store.close()


def test_engine_retries_retryable_stage_without_duplicate_candidate(tmp_path):
    store = JobStore(tmp_path / "state.sqlite")
    store.register_candidate("candidate", "lineage", "config", input_hash="input")
    attempts = 0

    def flaky(candidate):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RetryableStageError("temporary")
        return StageResult("IR_VALIDATED")

    engine = WorkflowEngine(store, "config")
    stage = WorkflowStage("validate", ("SEED_REGISTERED",), "IR_VALIDATED", flaky)
    assert engine.run("candidate", (stage,)).state == "SEED_REGISTERED"
    assert engine.run("candidate", (stage,)).state == "IR_VALIDATED"
    assert attempts == 2
    store.close()
