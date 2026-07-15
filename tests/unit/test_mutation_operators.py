from random import Random

import pytest

from openor_synth.mutations import add_activation_link, integerize_variable, relax_capacity_rhs, rescale_objective
from openor_synth.solvers.verify import verify_dual_solver
from openor_synth.templates import ProductionTemplate, instantiate


@pytest.fixture
def parent():
    template = ProductionTemplate()
    return instantiate(template, Random(42), "easy").ir


@pytest.mark.parametrize(
    "mutation",
    [
        lambda parent: relax_capacity_rhs(parent, 1.2),
        lambda parent: rescale_objective(parent, 1000),
        lambda parent: integerize_variable(parent, "make_0"),
        lambda parent: add_activation_link(parent, "make_0", fixed_cost=3, big_m=100),
    ],
)
def test_phase2_mutations_are_traceable_and_dual_solver_valid(parent, mutation):
    result = mutation(parent)
    assert result.parent.problem_id == parent.problem_id
    assert result.child.provenance["parent_problem_id"] == parent.problem_id
    assert result.changed_paths
    accepted, _ = verify_dual_solver(result.child, primary="highs", secondary="cbc", timeout_seconds=5)
    assert accepted
