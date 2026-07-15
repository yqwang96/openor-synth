from __future__ import annotations

from dataclasses import dataclass

from openor_synth.ir import InstanceIR, ir_diff


@dataclass(frozen=True)
class CorruptionResult:
    operator: str
    operator_version: str
    corrupted_ir: InstanceIR
    repair_patch: tuple[dict, ...]
    expected_diagnosis_labels: tuple[str, ...]

    @property
    def changed_paths(self) -> tuple[str, ...]:
        return tuple(item["path"] for item in ir_diff(self.repaired_ir, self.corrupted_ir))

    @property
    def repaired_ir(self) -> InstanceIR:
        # The gold instance is represented by the inverse patch's target value.
        # Callers persist it alongside this result rather than deriving it from LLM text.
        payload = self.corrupted_ir.model_dump(mode="json")
        for operation in self.repair_patch:
            _apply_patch(payload, operation)
        return InstanceIR.model_validate(payload)


def flip_objective_sense(gold: InstanceIR) -> CorruptionResult:
    payload = gold.model_dump(mode="json")
    original = payload["objective"]["sense"]
    payload["objective"]["sense"] = "minimize" if original == "maximize" else "maximize"
    return CorruptionResult(
        operator="flip_objective_sense",
        operator_version="1.0",
        corrupted_ir=InstanceIR.model_validate(payload),
        repair_patch=({"op": "replace", "path": "/objective/sense", "value": original},),
        expected_diagnosis_labels=("objective_direction",),
    )


def flip_constraint_sense(gold: InstanceIR, constraint_index: int) -> CorruptionResult:
    if not 0 <= constraint_index < len(gold.constraints):
        raise IndexError("constraint_index is out of range")
    payload = gold.model_dump(mode="json")
    original = payload["constraints"][constraint_index]["sense"]
    replacement = {"<=": ">=", ">=": "<=", "==": "<="}[original]
    payload["constraints"][constraint_index]["sense"] = replacement
    return CorruptionResult(
        operator="flip_constraint_sense",
        operator_version="1.0",
        corrupted_ir=InstanceIR.model_validate(payload),
        repair_patch=({"op": "replace", "path": f"/constraints/{constraint_index}/sense", "value": original},),
        expected_diagnosis_labels=("constraint_direction",),
    )


def replace_constraint_rhs(gold: InstanceIR, constraint_index: int, incorrect_rhs: float) -> CorruptionResult:
    if not 0 <= constraint_index < len(gold.constraints):
        raise IndexError("constraint_index is out of range")
    payload = gold.model_dump(mode="json")
    original = payload["constraints"][constraint_index]["rhs"]
    if incorrect_rhs == original:
        raise ValueError("incorrect_rhs must differ from the gold RHS")
    payload["constraints"][constraint_index]["rhs"] = incorrect_rhs
    return CorruptionResult(
        operator="replace_constraint_rhs",
        operator_version="1.0",
        corrupted_ir=InstanceIR.model_validate(payload),
        repair_patch=({"op": "replace", "path": f"/constraints/{constraint_index}/rhs", "value": original},),
        expected_diagnosis_labels=("rhs_wrong_parameter",),
    )


def relax_discrete_domain(gold: InstanceIR, variable_name: str) -> CorruptionResult:
    payload = gold.model_dump(mode="json")
    for variable_index, variable in enumerate(payload["variables"]):
        if variable["name"] == variable_name:
            original = variable["variable_type"]
            if original == "continuous":
                raise ValueError(f"variable is already continuous: {variable_name}")
            variable["variable_type"] = "continuous"
            break
    else:
        raise KeyError(f"unknown variable: {variable_name}")
    return CorruptionResult(
        operator="relax_discrete_domain",
        operator_version="1.0",
        corrupted_ir=InstanceIR.model_validate(payload),
        repair_patch=({"op": "replace", "path": f"/variables/{variable_index}/variable_type", "value": original},),
        expected_diagnosis_labels=("variable_domain",),
    )


def flip_objective_term_sign(gold: InstanceIR, variable_name: str) -> CorruptionResult:
    payload = gold.model_dump(mode="json")
    terms = payload["objective"]["expression"]["terms"]
    if variable_name not in terms:
        raise KeyError(f"variable has no objective term: {variable_name}")
    original = terms[variable_name]
    terms[variable_name] = -original
    return CorruptionResult("flip_objective_term_sign", "1.0", InstanceIR.model_validate(payload), ({"op": "replace", "path": f"/objective/expression/terms/{variable_name}", "value": original},), ("objective_coefficient_sign",))


def replace_constraint_coefficient(gold: InstanceIR, constraint_index: int, variable_name: str, incorrect_value: float) -> CorruptionResult:
    if not 0 <= constraint_index < len(gold.constraints):
        raise IndexError("constraint_index is out of range")
    payload = gold.model_dump(mode="json")
    terms = payload["constraints"][constraint_index]["expression"]["terms"]
    if variable_name not in terms:
        raise KeyError(f"variable has no coefficient in constraint: {variable_name}")
    original = terms[variable_name]
    if incorrect_value == original:
        raise ValueError("incorrect_value must differ from the gold coefficient")
    terms[variable_name] = incorrect_value
    return CorruptionResult("replace_constraint_coefficient", "1.0", InstanceIR.model_validate(payload), ({"op": "replace", "path": f"/constraints/{constraint_index}/expression/terms/{variable_name}", "value": original},), ("constraint_coefficient",))


def omit_constraint(gold: InstanceIR, constraint_index: int) -> CorruptionResult:
    if not 0 <= constraint_index < len(gold.constraints):
        raise IndexError("constraint_index is out of range")
    payload = gold.model_dump(mode="json")
    original = payload["constraints"].pop(constraint_index)
    return CorruptionResult("omit_constraint", "1.0", InstanceIR.model_validate(payload), ({"op": "add", "path": f"/constraints/{constraint_index}", "value": original},), ("missing_constraint",))


def omit_lower_bound(gold: InstanceIR, variable_name: str) -> CorruptionResult:
    payload = gold.model_dump(mode="json")
    for index, variable in enumerate(payload["variables"]):
        if variable["name"] == variable_name:
            original = variable["lower_bound"]
            if original is None:
                raise ValueError(f"variable has no explicit lower bound: {variable_name}")
            variable["lower_bound"] = None
            break
    else:
        raise KeyError(f"unknown variable: {variable_name}")
    return CorruptionResult("omit_lower_bound", "1.0", InstanceIR.model_validate(payload), ({"op": "replace", "path": f"/variables/{index}/lower_bound", "value": original},), ("missing_lower_bound",))


def replace_objective_constant(gold: InstanceIR, incorrect_value: float) -> CorruptionResult:
    payload = gold.model_dump(mode="json")
    original = payload["objective"]["expression"]["constant"]
    if incorrect_value == original:
        raise ValueError("incorrect_value must differ from the gold objective constant")
    payload["objective"]["expression"]["constant"] = incorrect_value
    return CorruptionResult("replace_objective_constant", "1.0", InstanceIR.model_validate(payload), ({"op": "replace", "path": "/objective/expression/constant", "value": original},), ("objective_constant",))


def swap_objective_coefficients(gold: InstanceIR, first_variable: str, second_variable: str) -> CorruptionResult:
    payload = gold.model_dump(mode="json")
    terms = payload["objective"]["expression"]["terms"]
    if first_variable == second_variable or first_variable not in terms or second_variable not in terms:
        raise ValueError("two distinct objective variables are required")
    first_value, second_value = terms[first_variable], terms[second_variable]
    if first_value == second_value:
        raise ValueError("objective coefficients must differ")
    terms[first_variable], terms[second_variable] = second_value, first_value
    return CorruptionResult(
        "swap_objective_coefficients",
        "1.0",
        InstanceIR.model_validate(payload),
        (
            {"op": "replace", "path": f"/objective/expression/terms/{first_variable}", "value": first_value},
            {"op": "replace", "path": f"/objective/expression/terms/{second_variable}", "value": second_value},
        ),
        ("objective_wrong_entity_index",),
    )


def _apply_patch(document: dict, operation: dict) -> None:
    path, value = operation["path"], operation["value"]
    segments = path.lstrip("/").split("/")
    current: object = document
    for segment in segments[:-1]:
        current = current[int(segment)] if isinstance(current, list) else current[segment]  # type: ignore[index]
    key = segments[-1]
    if isinstance(current, list):
        if operation["op"] == "add":
            current.insert(int(key), value)
        else:
            current[int(key)] = value
    else:
        current[key] = value
