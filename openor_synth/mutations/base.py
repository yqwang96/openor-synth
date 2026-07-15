from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from openor_synth.ir import InstanceIR, ir_diff

ExpectedRelation = Literal["same_mathematics", "unit_equivalent", "same_template_new_parameters", "child_structure", "known_corruption"]


@dataclass(frozen=True)
class MutationResult:
    operator: str
    operator_version: str
    level: Literal["representation", "parameter", "structure", "negative"]
    parent: InstanceIR
    child: InstanceIR
    expected_relation: ExpectedRelation
    rationale: str

    @property
    def changed_paths(self) -> tuple[str, ...]:
        return tuple(operation["path"] for operation in ir_diff(self.parent, self.child))


def child_payload(parent: InstanceIR, *, template_id: str | None = None, suffix: str) -> dict:
    payload = parent.model_dump(mode="json")
    provenance = dict(payload["provenance"])
    provenance["parent_problem_id"] = parent.problem_id
    provenance["mutation_path"] = [*provenance.get("mutation_path", []), suffix]
    payload["provenance"] = provenance
    payload["template_id"] = template_id or parent.template_id
    payload["problem_id"] = f"{parent.problem_id}__{suffix}"
    return payload
