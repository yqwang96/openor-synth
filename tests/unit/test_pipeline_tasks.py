import json
from random import Random

from openor_synth.config import AppConfig
from openor_synth.llm import OpenAICompatibleClient
from openor_synth.storage import JobStore
from openor_synth.templates import ProductionTemplate, instantiate
from openor_synth.workflow import PipelineTasks, WorkflowEngine


def test_pipeline_tasks_run_to_cross_solver_verified_and_resume_idempotently(tmp_path):
    config = AppConfig.model_validate(
        {
            "run": {"mode": "pilot", "seed": 42, "artifact_root": str(tmp_path / "artifacts"), "state_db": str(tmp_path / "state.sqlite")},
            "solvers": {"primary": {"backend": "highs", "timeout_seconds": 5}, "secondary": {"backend": "cbc", "timeout_seconds": 5}},
            "generation": {"families": ["production"], "difficulty_quota": {"easy": 1.0}, "views_per_instance": 1, "max_schema_repairs": 0, "max_semantic_repairs": 0, "require_dual_solver": True, "require_roundtrip": False},
            "curation": {"require_complete_license": True, "require_explicit_lineage": True, "max_constraint_violation": 1e-6, "max_integrality_violation": 1e-6},
        }
    )
    ir = instantiate(ProductionTemplate(), Random(42), "easy").ir
    record = {"record_id": ir.problem_id, "lineage_id": ir.lineage_id, "ir": ir.model_dump(mode="json")}
    store, tasks = JobStore(config.run.state_db), PipelineTasks(config)
    try:
        candidate_id, lineage_id, input_hash = tasks.submit(record)
        store.register_candidate(candidate_id, lineage_id, config.config_hash, state="INSTANCE_BUILT", input_hash=input_hash)
        engine = WorkflowEngine(store, config.config_hash)
        assert engine.run(candidate_id, tasks.stages()).state == "CROSS_SOLVER_VERIFIED"
        assert engine.run(candidate_id, tasks.stages()).state == "CROSS_SOLVER_VERIFIED"
    finally:
        store.close()


def test_pipeline_runs_renderer_reconstructor_and_roundtrip_stages(tmp_path):
    config = AppConfig.model_validate(
        {
            "run": {"mode": "pilot", "seed": 42, "artifact_root": str(tmp_path / "artifacts"), "state_db": str(tmp_path / "state.sqlite")},
            "solvers": {"primary": {"backend": "highs", "timeout_seconds": 5}, "secondary": {"backend": "cbc", "timeout_seconds": 5}},
            "generation": {"families": ["production"], "difficulty_quota": {"easy": 1.0}, "views_per_instance": 1, "max_schema_repairs": 0, "max_semantic_repairs": 0, "require_dual_solver": True, "require_roundtrip": True},
            "models": {
                "renderer": {"base_url": "http://renderer/v1", "model": "mock", "temperature": 0},
                "reconstructor": {"base_url": "http://reconstructor/v1", "model": "mock", "temperature": 0},
                "critic": {"base_url": "http://critic/v1", "model": "mock", "temperature": 0},
            },
            "curation": {"require_complete_license": True, "require_explicit_lineage": True, "max_constraint_violation": 1e-6, "max_integrality_violation": 1e-6},
        }
    )
    ir = instantiate(ProductionTemplate(), Random(42), "easy").ir

    def factory(model, cache):
        def transport(url, payload, headers, timeout):
            if "renderer" in url:
                content = json.dumps({"text": "A production problem", "bindings": {}})
            else:
                content = json.dumps({"ir": ir.model_dump(mode="json")})
            return {"choices": [{"message": {"content": content}}]}

        return OpenAICompatibleClient(model, cache, transport=transport)

    store = JobStore(config.run.state_db)
    try:
        tasks = PipelineTasks(config, store, factory)
        candidate_id, lineage_id, input_hash = tasks.submit({"record_id": ir.problem_id, "lineage_id": ir.lineage_id, "ir": ir.model_dump(mode="json")})
        store.register_candidate(candidate_id, lineage_id, config.config_hash, state="INSTANCE_BUILT", input_hash=input_hash)
        assert WorkflowEngine(store, config.config_hash).run(candidate_id, tasks.stages()).state == "ACCEPTED"
    finally:
        store.close()
