from random import Random

from openor_synth.evaluation import evaluate_strict_semantics
from openor_synth.experiments import summarize_evaluations
from openor_synth.templates import ProductionTemplate, instantiate
from openor_synth.training import TokenBudgetSampler, count_target_tokens


def test_token_budget_sampler_uses_assistant_targets_only():
    records = [{"messages": [{"role": "user", "content": "ignore these many words"}, {"role": "assistant", "content": "one two"}]}, {"messages": [{"role": "assistant", "content": "three four five"}]}]
    assert count_target_tokens(records[0]) == 2
    batches = TokenBudgetSampler(records, 3).batches()
    assert [batch.target_tokens for batch in batches] == [2, 3]


def test_strict_evaluator_requires_matching_verified_ir():
    ir = instantiate(ProductionTemplate(), Random(1), "easy").ir
    assert evaluate_strict_semantics(ir, ir, timeout_seconds=5).passed
    payload = ir.model_dump(mode="json")
    payload["objective"]["sense"] = "minimize"
    from openor_synth.ir import InstanceIR

    assert not evaluate_strict_semantics(InstanceIR.model_validate(payload), ir, timeout_seconds=5).passed


def test_experiment_summary_uses_target_tokens():
    summary = summarize_evaluations([{"method": "M1", "passed": True, "target_tokens": 10}, {"method": "M1", "passed": False, "target_tokens": 10}])
    assert summary["M1"]["strict_pass_at_1"] == 0.5
    assert summary["M1"]["strict_pass_per_million_target_tokens"] == 50_000.0
