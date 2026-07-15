from random import Random

import pytest

from openor_synth.solvers.verify import verify_dual_solver
from openor_synth.templates import (
    AssignmentTemplate,
    BlendingTemplate,
    FacilityLocationTemplate,
    KnapsackTemplate,
    NetworkFlowTemplate,
    ProductionTemplate,
    TransportationTemplate,
    WorkforceTemplate,
    default_registry,
    instantiate,
)


@pytest.mark.parametrize("template", [ProductionTemplate(), TransportationTemplate(), AssignmentTemplate(), BlendingTemplate(), KnapsackTemplate(), NetworkFlowTemplate(), WorkforceTemplate(), FacilityLocationTemplate()])
@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard"])
def test_programmatic_templates_are_reproducible_and_dual_solver_verified(template, difficulty):
    parameters = template.sample_parameters(Random(42), difficulty)
    assert parameters == template.sample_parameters(Random(42), difficulty)
    bundle = template.build_instance(parameters)
    assert bundle.validate_invariants() == ()
    accepted, _ = verify_dual_solver(bundle.ir, primary="highs", secondary="cbc", timeout_seconds=5)
    assert accepted


def test_registry_instantiation_has_reproducible_problem_and_lineage_ids():
    registry = default_registry()
    first = instantiate(registry.get("production"), Random(17), "medium")
    second = instantiate(registry.get("production"), Random(17), "medium")
    assert first.ir.problem_id == second.ir.problem_id
    assert first.ir.lineage_id == second.ir.lineage_id
    assert "pending" not in first.ir.problem_id
