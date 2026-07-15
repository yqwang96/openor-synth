from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass
from typing import Literal

import pulp

from openor_synth.ir import InstanceIR, check_feasibility


@dataclass(frozen=True)
class SolverCertificate:
    backend: str
    backend_version: str
    status: str
    objective: float | None
    primal_solution: dict[str, float | None]
    max_primal_residual: float | None
    max_integrality_residual: float | None
    runtime_seconds: float
    time_limit_seconds: float

    def to_dict(self) -> dict:
        return asdict(self)


def _compile(ir: InstanceIR) -> tuple[pulp.LpProblem, dict[str, pulp.LpVariable]]:
    sense = pulp.LpMinimize if ir.objective.sense == "minimize" else pulp.LpMaximize
    model = pulp.LpProblem(ir.problem_id, sense)
    categories = {"continuous": pulp.LpContinuous, "integer": pulp.LpInteger, "binary": pulp.LpBinary}
    variables = {
        variable.name: pulp.LpVariable(
            variable.name, variable.lower_bound, variable.upper_bound, categories[variable.variable_type]
        )
        for variable in ir.variables
    }

    def expression(terms):
        return pulp.lpSum(coefficient * variables[name] for name, coefficient in terms.terms.items()) + terms.constant

    model += expression(ir.objective.expression)
    for constraint in ir.constraints:
        lhs = expression(constraint.expression)
        if constraint.sense == "<=":
            model += lhs <= constraint.rhs, constraint.name
        elif constraint.sense == ">=":
            model += lhs >= constraint.rhs, constraint.name
        else:
            model += lhs == constraint.rhs, constraint.name
    return model, variables


def solve(ir: InstanceIR, *, backend: Literal["cbc", "highs"], timeout_seconds: float) -> SolverCertificate:
    model, variables = _compile(ir)
    if backend == "cbc":
        solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=timeout_seconds)
    else:
        solver = pulp.HiGHS(msg=False, timeLimit=timeout_seconds)
        if not solver.available():
            raise RuntimeError("HiGHS is unavailable; install highspy or select CBC")
    started = time.monotonic()
    code = model.solve(solver)
    values = {
        name: (float(variable.value()) if variable.value() is not None else None)
        for name, variable in variables.items()
    }
    report = check_feasibility(ir, values)
    objective = pulp.value(model.objective)
    return SolverCertificate(
        backend=backend,
        backend_version=_backend_version(backend),
        status=_normalize_status(pulp.LpStatus.get(code, str(code))),
        objective=float(objective) if objective is not None else None,
        primal_solution=values,
        max_primal_residual=report.max_primal_residual,
        max_integrality_residual=report.max_integrality_violation,
        runtime_seconds=time.monotonic() - started,
        time_limit_seconds=timeout_seconds,
    )


def _normalize_status(raw_status: str) -> str:
    return {
        "OPTIMAL": "OPTIMAL",
        "INFEASIBLE": "INFEASIBLE",
        "UNBOUNDED": "UNBOUNDED",
        "NOT SOLVED": "TIME_LIMIT",
        "UNDEFINED": "ERROR",
    }.get(raw_status.upper(), "ERROR")


def _backend_version(backend: str) -> str:
    if backend == "highs":
        try:
            import highspy

            return highspy.Highs().version()
        except ImportError:
            return "unavailable"
    return f"pulp-{pulp.__version__}"


def verify_dual_solver(
    ir: InstanceIR,
    *,
    primary: str,
    secondary: str,
    timeout_seconds: float,
    absolute_tolerance: float = 1e-6,
    relative_tolerance: float = 1e-6,
    integrality_tolerance: float = 1e-6,
) -> tuple[bool, tuple[SolverCertificate, SolverCertificate]]:
    first = solve(ir, backend=primary, timeout_seconds=timeout_seconds)  # type: ignore[arg-type]
    second = solve(ir, backend=secondary, timeout_seconds=timeout_seconds)  # type: ignore[arg-type]
    certificates = (first, second)
    if any(certificate.status != "OPTIMAL" or certificate.objective is None for certificate in certificates):
        return False, certificates
    if any(
        certificate.max_primal_residual is None
        or certificate.max_integrality_residual is None
        or certificate.max_primal_residual > absolute_tolerance
        or certificate.max_integrality_residual > integrality_tolerance
        for certificate in certificates
    ):
        return False, certificates
    return math.isclose(
        first.objective, second.objective, abs_tol=absolute_tolerance, rel_tol=relative_tolerance
    ), certificates
