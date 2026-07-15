from __future__ import annotations

from dataclasses import dataclass

from openor_synth.ir import InstanceIR
from openor_synth.mutations import (
    CorruptionResult,
    MutationResult,
    add_activation_link,
    add_binary_cardinality_limit,
    add_minimum_binary_selection,
    add_redundant_lower_bound,
    add_total_continuous_capacity,
    flip_constraint_sense,
    flip_objective_sense,
    flip_objective_term_sign,
    integerize_variable,
    omit_constraint,
    omit_lower_bound,
    permute_objective_coefficients,
    perturb_objective_coefficients,
    relax_capacity_rhs,
    relax_discrete_domain,
    replace_constraint_coefficient,
    replace_constraint_rhs,
    replace_objective_constant,
    rescale_objective,
    rescale_variable_units,
    scale_constraint_units,
    shift_objective_constant,
    swap_objective_coefficients,
    tighten_capacity_rhs,
)


@dataclass(frozen=True)
class Expansion:
    kind: str
    child: InstanceIR
    parent: InstanceIR
    mutation: MutationResult | CorruptionResult


def expand(parent: InstanceIR, *, parameter_operators: tuple[str, ...], structural_operators: tuple[str, ...], negative_operators: tuple[str, ...]) -> tuple[Expansion, ...]:
    """Expand one gold IR deterministically; unknown configured operators fail closed."""
    positive: list[MutationResult] = []
    for operator in parameter_operators:
        if operator == "relax_capacity_rhs":
            if any(constraint.sense == "<=" for constraint in parent.constraints):
                positive.append(relax_capacity_rhs(parent, 1.2))
        elif operator == "tighten_capacity_rhs":
            if parent.constraints and all(constraint.sense == "<=" and constraint.rhs > 0 for constraint in parent.constraints):
                positive.append(tighten_capacity_rhs(parent, 0.8))
        elif operator == "rescale_objective":
            positive.append(rescale_objective(parent, 1000.0))
        elif operator == "scale_constraint_units":
            positive.append(scale_constraint_units(parent, 10.0))
        elif operator == "perturb_objective_coefficients":
            positive.append(perturb_objective_coefficients(parent, 1.1))
        elif operator == "permute_objective_coefficients":
            if len(parent.objective.expression.terms) >= 2:
                positive.append(permute_objective_coefficients(parent))
        elif operator == "shift_objective_constant":
            positive.append(shift_objective_constant(parent, 1.0))
        elif operator == "rescale_variable_units":
            if variable_name := _first_continuous_variable(parent):
                positive.append(rescale_variable_units(parent, variable_name, 10.0))
        else:
            raise ValueError(f"unsupported parameter operator: {operator}")
    for operator in structural_operators:
        variable_name = _first_continuous_variable(parent)
        if operator == "integerize_variable":
            if variable_name is not None:
                positive.append(integerize_variable(parent, variable_name))
        elif operator == "add_activation_link":
            if variable_name is not None:
                positive.append(add_activation_link(parent, variable_name, fixed_cost=3.0, big_m=_safe_big_m(parent, variable_name)))
        elif operator == "add_redundant_lower_bound":
            if variable_name is not None:
                positive.append(add_redundant_lower_bound(parent, variable_name))
        elif operator == "add_total_continuous_capacity":
            if variable_name is not None:
                positive.append(add_total_continuous_capacity(parent, 1_000_000.0))
        elif operator == "add_binary_cardinality_limit":
            binary_count = sum(variable.variable_type == "binary" for variable in parent.variables)
            if binary_count > 1 and not any(constraint.sense == "==" for constraint in parent.constraints):
                positive.append(add_binary_cardinality_limit(parent, binary_count - 1))
        elif operator == "add_minimum_binary_selection":
            if any(variable.variable_type == "binary" for variable in parent.variables):
                positive.append(add_minimum_binary_selection(parent))
        else:
            raise ValueError(f"unsupported structural operator: {operator}")

    negative: list[CorruptionResult] = []
    for operator in negative_operators:
        if operator == "flip_objective_sense":
            negative.append(flip_objective_sense(parent))
        elif operator == "flip_constraint_sense":
            negative.append(flip_constraint_sense(parent, 0))
        elif operator == "replace_constraint_rhs":
            negative.append(replace_constraint_rhs(parent, 0, parent.constraints[0].rhs + 1.0))
        elif operator == "relax_discrete_domain":
            discrete = next((variable for variable in parent.variables if variable.variable_type != "continuous"), None)
            if discrete is not None:
                negative.append(relax_discrete_domain(parent, discrete.name))
        elif operator == "flip_objective_term_sign":
            negative.append(flip_objective_term_sign(parent, next(iter(parent.objective.expression.terms))))
        elif operator == "replace_constraint_coefficient":
            name, coefficient = next(iter(parent.constraints[0].expression.terms.items()))
            negative.append(replace_constraint_coefficient(parent, 0, name, coefficient + 1.0))
        elif operator == "omit_constraint":
            negative.append(omit_constraint(parent, 0))
        elif operator == "omit_lower_bound":
            variable = next(variable for variable in parent.variables if variable.lower_bound is not None)
            negative.append(omit_lower_bound(parent, variable.name))
        elif operator == "replace_objective_constant":
            negative.append(replace_objective_constant(parent, parent.objective.expression.constant + 1.0))
        elif operator == "swap_objective_coefficients":
            objective_names = tuple(parent.objective.expression.terms)
            if len(objective_names) >= 2:
                try:
                    negative.append(swap_objective_coefficients(parent, objective_names[0], objective_names[1]))
                except ValueError:
                    pass
        else:
            raise ValueError(f"unsupported negative operator: {operator}")
    return tuple(
        [Expansion("positive", result.child, parent, result) for result in positive]
        + [Expansion("repair", result.corrupted_ir, parent, result) for result in negative]
    )


def _first_continuous_variable(ir: InstanceIR) -> str | None:
    for variable in ir.variables:
        if variable.variable_type == "continuous":
            return variable.name
    return None


def _safe_big_m(ir: InstanceIR, variable_name: str) -> float:
    bounds: list[float] = []
    for constraint in ir.constraints:
        coefficient = constraint.expression.terms.get(variable_name)
        if constraint.sense == "<=" and coefficient is not None and coefficient > 0 and constraint.rhs >= 0:
            bounds.append(constraint.rhs / coefficient)
    # Generic IR cannot infer capacity carried by another binary variable (as in
    # facility location), so a small row-local RHS can be unsound. Templates may
    # later supply tighter certified bounds; this generic fallback prioritizes
    # preserving feasibility of the structural child.
    return max(1_000_000.0, min(bounds, default=1_000_000.0))
