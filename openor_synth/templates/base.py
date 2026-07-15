from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import Protocol

from openor_synth.ir import InstanceIR, check_feasibility


@dataclass(frozen=True)
class InstanceBundle:
    ir: InstanceIR
    parameters: dict[str, object]
    constructive_solution: dict[str, float]

    def validate_invariants(self) -> tuple[str, ...]:
        report = check_feasibility(self.ir, self.constructive_solution)
        errors: list[str] = []
        if not report.is_complete or report.max_primal_residual != 0.0:
            errors.append("constructive_solution_is_not_primal_feasible")
        if report.max_integrality_violation not in (0.0, None):
            errors.append("constructive_solution_violates_integrality")
        return tuple(errors)


class ProblemTemplate(Protocol):
    template_id: str
    version: str
    domain: str
    problem_type: str

    def sample_parameters(self, rng: Random, difficulty_target: str) -> dict[str, object]: ...

    def build_instance(self, parameters: dict[str, object]) -> InstanceBundle: ...

    def semantic_slots(self, parameters: dict[str, object]) -> dict[str, object]: ...
