from __future__ import annotations

from collections.abc import Iterator
from random import Random

from openor_synth.hashing import sha256_json
from openor_synth.templates.assignment import AssignmentTemplate
from openor_synth.templates.base import InstanceBundle, ProblemTemplate
from openor_synth.templates.blending import BlendingTemplate
from openor_synth.templates.facility_location import FacilityLocationTemplate
from openor_synth.templates.knapsack import KnapsackTemplate
from openor_synth.templates.network_flow import NetworkFlowTemplate
from openor_synth.templates.production import ProductionTemplate
from openor_synth.templates.transportation import TransportationTemplate
from openor_synth.templates.workforce import WorkforceTemplate


class TemplateRegistry:
    def __init__(self, templates: tuple[ProblemTemplate, ...] = ()) -> None:
        self._templates: dict[str, ProblemTemplate] = {}
        for template in templates:
            self.register(template)

    def register(self, template: ProblemTemplate) -> None:
        if template.domain in self._templates:
            raise ValueError(f"template domain already registered: {template.domain}")
        self._templates[template.domain] = template

    def get(self, domain: str) -> ProblemTemplate:
        try:
            return self._templates[domain]
        except KeyError as error:
            raise KeyError(f"unknown template domain: {domain}") from error

    def domains(self) -> tuple[str, ...]:
        return tuple(sorted(self._templates))

    def __iter__(self) -> Iterator[ProblemTemplate]:
        return iter(self._templates.values())


def default_registry() -> TemplateRegistry:
    return TemplateRegistry((ProductionTemplate(), TransportationTemplate(), AssignmentTemplate(), BlendingTemplate(), KnapsackTemplate(), NetworkFlowTemplate(), WorkforceTemplate(), FacilityLocationTemplate()))


def instantiate(template: ProblemTemplate, rng: Random, difficulty: str, *, lineage_id: str | None = None) -> InstanceBundle:
    """Build a deterministic instance and assign IDs from immutable inputs."""
    parameters = template.sample_parameters(rng, difficulty)
    bundle = template.build_instance(parameters)
    parameter_hash = sha256_json({"template_id": template.template_id, "parameters": parameters})
    problem_id = f"{template.domain}__{template.version}__{parameter_hash[:16]}"
    payload = bundle.ir.model_dump(mode="json")
    payload["problem_id"] = problem_id
    payload["lineage_id"] = lineage_id or f"{template.template_id}__{parameter_hash[:16]}"
    return InstanceBundle(
        ir=bundle.ir.__class__.model_validate(payload),
        parameters=bundle.parameters,
        constructive_solution=bundle.constructive_solution,
    )
