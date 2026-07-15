import pytest

from openor_synth.ir import InstanceIR, lint_ir


def payload():
    return {
        "problem_id": "toy",
        "lineage_id": "toy-v1",
        "template_id": "toy/v1",
        "problem_type": "LP",
        "variables": [{"name": "x", "lower_bound": 0}],
        "objective": {"sense": "maximize", "expression": {"terms": {"x": 2}}},
        "constraints": [{"name": "cap", "expression": {"terms": {"x": 1}}, "sense": "<=", "rhs": 3}],
    }


def test_canonical_hash_is_stable():
    assert InstanceIR.model_validate(payload()).canonical_hash == InstanceIR.model_validate(payload()).canonical_hash


def test_ir_rejects_unknown_variable():
    invalid = payload()
    invalid["objective"]["expression"]["terms"] = {"unknown": 1}
    with pytest.raises(ValueError, match="undeclared"):
        InstanceIR.model_validate(invalid)


def test_ir_linter_reports_zero_and_duplicate_constraint():
    candidate = payload()
    candidate["objective"]["expression"]["terms"]["x"] = 0
    candidate["constraints"].append(candidate["constraints"][0].copy() | {"name": "cap_duplicate"})
    issue_codes = {issue.code for issue in lint_ir(InstanceIR.model_validate(candidate))}
    assert {"zero_coefficient", "duplicate_constraint"} <= issue_codes
