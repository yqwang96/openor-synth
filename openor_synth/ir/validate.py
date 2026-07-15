from __future__ import annotations

from dataclasses import asdict, dataclass

from openor_synth.ir.models import InstanceIR, LinearExpression


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    path: str
    severity: str
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def lint_ir(ir: InstanceIR) -> tuple[ValidationIssue, ...]:
    """Report non-schema modelling smells that require explicit review."""
    issues: list[ValidationIssue] = []
    _lint_expression(ir.objective.expression, "/objective/expression", issues)
    if not ir.objective.expression.terms:
        issues.append(ValidationIssue("empty_objective", "/objective/expression/terms", "warning", "objective has no variable terms"))

    seen_rows: set[tuple] = set()
    for index, constraint in enumerate(ir.constraints):
        path = f"/constraints/{index}"
        _lint_expression(constraint.expression, f"{path}/expression", issues)
        if not constraint.expression.terms:
            issues.append(ValidationIssue("constant_constraint", path, "warning", "constraint has no variable terms"))
        signature = (
            tuple(sorted((name, coefficient) for name, coefficient in constraint.expression.terms.items() if coefficient != 0)),
            constraint.expression.constant,
            constraint.sense,
            constraint.rhs,
        )
        if signature in seen_rows:
            issues.append(ValidationIssue("duplicate_constraint", path, "warning", "constraint duplicates an earlier row"))
        seen_rows.add(signature)
    return tuple(issues)


def _lint_expression(expression: LinearExpression, path: str, issues: list[ValidationIssue]) -> None:
    for name, coefficient in expression.terms.items():
        if coefficient == 0:
            issues.append(ValidationIssue("zero_coefficient", f"{path}/terms/{name}", "warning", "term coefficient is zero"))
