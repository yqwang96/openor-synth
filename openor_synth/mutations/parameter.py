from __future__ import annotations

from openor_synth.ir import InstanceIR
from openor_synth.mutations.base import MutationResult, child_payload


def relax_capacity_rhs(parent: InstanceIR, factor: float) -> MutationResult:
    if factor <= 1:
        raise ValueError("factor must be greater than one to preserve the constructive feasible solution")
    payload = child_payload(parent, suffix=f"relax_capacity_rhs_v1_{factor:g}")
    for constraint in payload["constraints"]:
        if constraint["sense"] == "<=":
            constraint["rhs"] *= factor
    child = InstanceIR.model_validate(payload)
    return MutationResult(
        operator="relax_capacity_rhs",
        operator_version="1.0",
        level="parameter",
        parent=parent,
        child=child,
        expected_relation="same_template_new_parameters",
        rationale="relaxes every upper-capacity RHS while retaining the template structure",
    )


def rescale_objective(parent: InstanceIR, factor: float) -> MutationResult:
    if factor <= 0:
        raise ValueError("factor must be positive")
    payload = child_payload(parent, suffix=f"rescale_objective_v1_{factor:g}")
    expression = payload["objective"]["expression"]
    expression["terms"] = {name: coefficient * factor for name, coefficient in expression["terms"].items()}
    expression["constant"] *= factor
    child = InstanceIR.model_validate(payload)
    return MutationResult(
        operator="rescale_objective",
        operator_version="1.0",
        level="parameter",
        parent=parent,
        child=child,
        expected_relation="unit_equivalent",
        rationale="uses a positive objective-unit conversion and preserves all optimal decisions",
    )


def tighten_capacity_rhs(parent: InstanceIR, factor: float) -> MutationResult:
    if not 0 < factor < 1:
        raise ValueError("factor must be between zero and one")
    payload = child_payload(parent, suffix=f"tighten_capacity_rhs_v1_{factor:g}")
    for constraint in payload["constraints"]:
        if constraint["sense"] == "<=":
            constraint["rhs"] *= factor
    return MutationResult("tighten_capacity_rhs", "1.0", "parameter", parent, InstanceIR.model_validate(payload), "same_template_new_parameters", "tightens upper-capacity RHS values while preserving the zero solution")


def scale_constraint_units(parent: InstanceIR, factor: float) -> MutationResult:
    if factor <= 0:
        raise ValueError("factor must be positive")
    payload = child_payload(parent, suffix=f"scale_constraint_units_v1_{factor:g}")
    for constraint in payload["constraints"]:
        expression = constraint["expression"]
        expression["terms"] = {name: coefficient * factor for name, coefficient in expression["terms"].items()}
        expression["constant"] *= factor
        constraint["rhs"] *= factor
    return MutationResult("scale_constraint_units", "1.0", "parameter", parent, InstanceIR.model_validate(payload), "unit_equivalent", "rescales every constraint row by one positive unit factor")


def perturb_objective_coefficients(parent: InstanceIR, factor: float) -> MutationResult:
    if factor <= 0 or factor == 1:
        raise ValueError("factor must be positive and differ from one")
    payload = child_payload(parent, suffix=f"perturb_objective_coefficients_v1_{factor:g}")
    terms = payload["objective"]["expression"]["terms"]
    for index, name in enumerate(sorted(terms)):
        terms[name] *= factor if index % 2 == 0 else 1 / factor
    return MutationResult("perturb_objective_coefficients", "1.0", "parameter", parent, InstanceIR.model_validate(payload), "same_template_new_parameters", "perturbs alternating objective coefficients without changing feasibility")


def permute_objective_coefficients(parent: InstanceIR) -> MutationResult:
    payload = child_payload(parent, suffix="permute_objective_coefficients_v1")
    terms = payload["objective"]["expression"]["terms"]
    names = sorted(terms)
    if len(names) < 2:
        raise ValueError("at least two objective terms are required")
    values = [terms[name] for name in names]
    for index, name in enumerate(names):
        terms[name] = values[(index + 1) % len(values)]
    return MutationResult("permute_objective_coefficients", "1.0", "parameter", parent, InstanceIR.model_validate(payload), "same_template_new_parameters", "permutes costs or rewards among existing entities")


def shift_objective_constant(parent: InstanceIR, offset: float) -> MutationResult:
    if offset == 0:
        raise ValueError("offset must be non-zero")
    payload = child_payload(parent, suffix=f"shift_objective_constant_v1_{offset:g}")
    payload["objective"]["expression"]["constant"] += offset
    return MutationResult("shift_objective_constant", "1.0", "parameter", parent, InstanceIR.model_validate(payload), "unit_equivalent", "adds a decision-independent objective offset")


def rescale_variable_units(parent: InstanceIR, variable_name: str, factor: float) -> MutationResult:
    if factor <= 0:
        raise ValueError("factor must be positive")
    payload = child_payload(parent, suffix=f"rescale_variable_units_v1_{variable_name}_{factor:g}")
    for variable in payload["variables"]:
        if variable["name"] == variable_name:
            if variable["variable_type"] != "continuous":
                raise ValueError("unit rescaling only supports continuous variables")
            variable["lower_bound"] = variable["lower_bound"] / factor if variable["lower_bound"] is not None else None
            variable["upper_bound"] = variable["upper_bound"] / factor if variable["upper_bound"] is not None else None
            break
    else:
        raise KeyError(f"unknown variable: {variable_name}")
    for expression in [payload["objective"]["expression"], *(constraint["expression"] for constraint in payload["constraints"])]:
        if variable_name in expression["terms"]:
            expression["terms"][variable_name] *= factor
    return MutationResult("rescale_variable_units", "1.0", "parameter", parent, InstanceIR.model_validate(payload), "unit_equivalent", "changes the declared unit of one continuous decision variable")
