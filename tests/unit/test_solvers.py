from openor_synth.ir import InstanceIR
from openor_synth.solvers.verify import solve, verify_dual_solver


def test_cbc_solves_simple_lp():
    ir = InstanceIR.model_validate(
        {
            "problem_id": "solver_toy",
            "lineage_id": "solver_toy",
            "template_id": "toy/v1",
            "problem_type": "LP",
            "variables": [{"name": "x", "lower_bound": 0}],
            "objective": {"sense": "maximize", "expression": {"terms": {"x": 2}}},
            "constraints": [{"name": "cap", "expression": {"terms": {"x": 1}}, "sense": "<=", "rhs": 3}],
        }
    )
    certificate = solve(ir, backend="cbc", timeout_seconds=5)
    assert certificate.status == "OPTIMAL"
    assert certificate.objective == 6.0
    assert certificate.max_primal_residual == 0.0
    assert certificate.backend_version.startswith("pulp-")
    assert certificate.time_limit_seconds == 5


def test_dual_solver_accepts_zero_residuals():
    ir = InstanceIR.model_validate(
        {
            "problem_id": "dual_solver_toy",
            "lineage_id": "dual_solver_toy",
            "template_id": "toy/v1",
            "problem_type": "LP",
            "variables": [{"name": "x", "lower_bound": 0}],
            "objective": {"sense": "maximize", "expression": {"terms": {"x": 2}}},
            "constraints": [{"name": "cap", "expression": {"terms": {"x": 1}}, "sense": "<=", "rhs": 3}],
        }
    )
    accepted, certificates = verify_dual_solver(ir, primary="cbc", secondary="cbc", timeout_seconds=5)
    assert accepted
    assert all(certificate.max_primal_residual == 0.0 for certificate in certificates)


def test_dual_solver_rejects_infeasible_model():
    ir = InstanceIR.model_validate(
        {
            "problem_id": "infeasible_toy",
            "lineage_id": "infeasible_toy",
            "template_id": "toy/v1",
            "problem_type": "LP",
            "variables": [{"name": "x", "lower_bound": 0}],
            "objective": {"sense": "minimize", "expression": {"terms": {"x": 1}}},
            "constraints": [{"name": "impossible", "expression": {"terms": {"x": 1}}, "sense": "<=", "rhs": -1}],
        }
    )
    accepted, certificates = verify_dual_solver(ir, primary="cbc", secondary="cbc", timeout_seconds=5)
    assert not accepted
    assert [certificate.status for certificate in certificates] == ["INFEASIBLE", "INFEASIBLE"]
