from openor_synth.ir import InstanceIR, check_feasibility, ir_diff


def integer_ir() -> InstanceIR:
    return InstanceIR.model_validate(
        {
            "problem_id": "integer-toy",
            "lineage_id": "integer-toy",
            "template_id": "toy/v1",
            "problem_type": "MILP",
            "variables": [
                {"name": "x", "variable_type": "integer", "lower_bound": 0, "upper_bound": 4},
                {"name": "y", "lower_bound": 0},
            ],
            "objective": {"sense": "minimize", "expression": {"terms": {"x": 2, "y": 1}}},
            "constraints": [{"name": "need", "expression": {"terms": {"x": 1, "y": 1}}, "sense": ">=", "rhs": 3}],
        }
    )


def test_feasibility_recomputes_constraints_bounds_and_integrality():
    report = check_feasibility(integer_ir(), {"x": 4.5, "y": -1.0})
    assert report.is_complete
    assert report.max_constraint_violation == 0.0
    assert report.max_bound_violation == 1.0
    assert report.max_integrality_violation == 0.5
    assert report.max_primal_residual == 1.0


def test_feasibility_rejects_partial_solution():
    assert not check_feasibility(integer_ir(), {"x": 1.0}).is_complete


def test_ir_diff_identifies_changed_constraint_direction():
    before = integer_ir()
    payload = before.model_dump(mode="json")
    payload["constraints"][0]["sense"] = "<="
    patch = ir_diff(before, InstanceIR.model_validate(payload))
    assert {"op": "replace", "path": "/constraints/0/sense", "value": "<="} in patch
