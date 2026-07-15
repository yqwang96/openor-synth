from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass

from openor_synth.ir.models import InstanceIR, LinearExpression


@dataclass(frozen=True)
class FeasibilityReport:
    is_complete: bool
    max_constraint_violation: float | None
    max_bound_violation: float | None
    max_integrality_violation: float | None
    objective_value: float | None

    @property
    def max_primal_residual(self) -> float | None:
        if not self.is_complete:
            return None
        return max(self.max_constraint_violation or 0.0, self.max_bound_violation or 0.0)

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_expression(expression: LinearExpression, solution: Mapping[str, float]) -> float:
    return expression.constant + sum(coefficient * solution[name] for name, coefficient in expression.terms.items())


def check_feasibility(ir: InstanceIR, solution: Mapping[str, float | None]) -> FeasibilityReport:
    """Recompute all IR feasibility quantities without consulting a solver."""
    if set(solution) != {variable.name for variable in ir.variables} or any(value is None for value in solution.values()):
        return FeasibilityReport(False, None, None, None, None)
    values = {name: float(value) for name, value in solution.items() if value is not None}
    if any(not math.isfinite(value) for value in values.values()):
        return FeasibilityReport(False, None, None, None, None)

    constraint_violations: list[float] = []
    for constraint in ir.constraints:
        lhs = evaluate_expression(constraint.expression, values)
        if constraint.sense == "<=":
            constraint_violations.append(max(0.0, lhs - constraint.rhs))
        elif constraint.sense == ">=":
            constraint_violations.append(max(0.0, constraint.rhs - lhs))
        else:
            constraint_violations.append(abs(lhs - constraint.rhs))

    bound_violations: list[float] = []
    integrality_violations: list[float] = []
    for variable in ir.variables:
        value = values[variable.name]
        if variable.lower_bound is not None:
            bound_violations.append(max(0.0, variable.lower_bound - value))
        if variable.upper_bound is not None:
            bound_violations.append(max(0.0, value - variable.upper_bound))
        if variable.variable_type != "continuous":
            integrality_violations.append(abs(value - round(value)))

    return FeasibilityReport(
        True,
        max(constraint_violations, default=0.0),
        max(bound_violations, default=0.0),
        max(integrality_violations, default=0.0),
        evaluate_expression(ir.objective.expression, values),
    )
