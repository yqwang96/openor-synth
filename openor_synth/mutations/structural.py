from __future__ import annotations

from openor_synth.ir import InstanceIR
from openor_synth.mutations.base import MutationResult, child_payload


def integerize_variable(parent: InstanceIR, variable_name: str) -> MutationResult:
    payload = child_payload(parent, template_id=f"{parent.template_id}/integerized/v1", suffix=f"integerize_v1_{variable_name}")
    for variable in payload["variables"]:
        if variable["name"] == variable_name:
            if variable["variable_type"] != "continuous":
                raise ValueError(f"variable is already discrete: {variable_name}")
            variable["variable_type"] = "integer"
            payload["problem_type"] = "MILP"
            break
    else:
        raise KeyError(f"unknown variable: {variable_name}")
    child = InstanceIR.model_validate(payload)
    return MutationResult(
        operator="integerize_variable",
        operator_version="1.0",
        level="structure",
        parent=parent,
        child=child,
        expected_relation="child_structure",
        rationale="changes one decision domain from continuous to integer",
    )


def add_activation_link(parent: InstanceIR, variable_name: str, fixed_cost: float, big_m: float) -> MutationResult:
    if fixed_cost <= 0 or big_m <= 0:
        raise ValueError("fixed_cost and big_m must be positive")
    activation_name = f"activate_{variable_name}"
    payload = child_payload(parent, template_id=f"{parent.template_id}/activation/v1", suffix=f"activation_v1_{variable_name}")
    if any(variable["name"] == variable_name for variable in payload["variables"]) is False:
        raise KeyError(f"unknown variable: {variable_name}")
    payload["variables"].append({"name": activation_name, "variable_type": "binary", "lower_bound": 0, "upper_bound": 1})
    payload["problem_type"] = "MILP"
    payload["objective"]["expression"]["terms"][activation_name] = -fixed_cost if payload["objective"]["sense"] == "maximize" else fixed_cost
    payload["constraints"].append(
        {
            "name": f"link_{variable_name}",
            "expression": {"terms": {variable_name: 1, activation_name: -big_m}},
            "sense": "<=",
            "rhs": 0,
        }
    )
    child = InstanceIR.model_validate(payload)
    return MutationResult(
        operator="add_activation_link",
        operator_version="1.0",
        level="structure",
        parent=parent,
        child=child,
        expected_relation="child_structure",
        rationale="adds a binary activation decision, fixed cost, and linking constraint",
    )


def add_redundant_lower_bound(parent: InstanceIR, variable_name: str) -> MutationResult:
    variable = next((item for item in parent.variables if item.name == variable_name), None)
    if variable is None or variable.lower_bound is None:
        raise ValueError("variable must have an explicit lower bound")
    payload = child_payload(parent, template_id=f"{parent.template_id}/explicit_bounds/v1", suffix=f"explicit_lower_bound_v1_{variable_name}")
    payload["constraints"].append({"name": f"explicit_lower_{variable_name}", "expression": {"terms": {variable_name: 1}}, "sense": ">=", "rhs": variable.lower_bound})
    return MutationResult("add_redundant_lower_bound", "1.0", "structure", parent, InstanceIR.model_validate(payload), "child_structure", "makes an implicit variable lower bound explicit as a linear constraint")


def add_binary_cardinality_limit(parent: InstanceIR, limit: int) -> MutationResult:
    binary_names = [variable.name for variable in parent.variables if variable.variable_type == "binary"]
    if not binary_names or not 0 <= limit < len(binary_names):
        raise ValueError("limit must select a proper subset of existing binary variables")
    payload = child_payload(parent, template_id=f"{parent.template_id}/cardinality/v1", suffix=f"binary_cardinality_v1_{limit}")
    payload["constraints"].append({"name": "binary_cardinality", "expression": {"terms": {name: 1 for name in binary_names}}, "sense": "<=", "rhs": limit})
    return MutationResult("add_binary_cardinality_limit", "1.0", "structure", parent, InstanceIR.model_validate(payload), "child_structure", "adds an at-most selection constraint over binary decisions")


def add_total_continuous_capacity(parent: InstanceIR, upper_bound: float) -> MutationResult:
    names = [variable.name for variable in parent.variables if variable.variable_type == "continuous"]
    if not names or upper_bound <= 0:
        raise ValueError("positive capacity and at least one continuous variable are required")
    payload = child_payload(parent, template_id=f"{parent.template_id}/aggregate_capacity/v1", suffix=f"aggregate_capacity_v1_{upper_bound:g}")
    payload["constraints"].append({"name": "aggregate_continuous_capacity", "expression": {"terms": {name: 1 for name in names}}, "sense": "<=", "rhs": upper_bound})
    return MutationResult("add_total_continuous_capacity", "1.0", "structure", parent, InstanceIR.model_validate(payload), "child_structure", "adds a cross-entity aggregate resource constraint")


def add_minimum_binary_selection(parent: InstanceIR, minimum: int = 1) -> MutationResult:
    binary_names = [variable.name for variable in parent.variables if variable.variable_type == "binary"]
    if not binary_names or not 0 < minimum <= len(binary_names):
        raise ValueError("minimum must be a positive feasible count of binary variables")
    payload = child_payload(parent, template_id=f"{parent.template_id}/minimum_selection/v1", suffix=f"minimum_selection_v1_{minimum}")
    payload["constraints"].append({"name": "minimum_binary_selection", "expression": {"terms": {name: 1 for name in binary_names}}, "sense": ">=", "rhs": minimum})
    return MutationResult("add_minimum_binary_selection", "1.0", "structure", parent, InstanceIR.model_validate(payload), "child_structure", "adds a minimum-selection business rule over binary decisions")
