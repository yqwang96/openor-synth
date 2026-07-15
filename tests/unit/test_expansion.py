from random import Random

from openor_synth.solvers.verify import verify_dual_solver
from openor_synth.templates import ProductionTemplate, instantiate
from openor_synth.workflow import expand


def test_expansion_creates_verified_positive_and_repair_children():
    parent = instantiate(ProductionTemplate(), Random(17), "medium").ir
    expansions = expand(
        parent,
        parameter_operators=("relax_capacity_rhs", "rescale_objective"),
        structural_operators=("integerize_variable", "add_activation_link"),
        negative_operators=("flip_objective_sense", "flip_constraint_sense", "replace_constraint_rhs"),
    )
    assert len(expansions) == 7
    assert {item.kind for item in expansions} == {"positive", "repair"}
    for item in expansions:
        assert item.parent.problem_id == parent.problem_id
        if item.kind == "positive":
            accepted, _ = verify_dual_solver(item.child, primary="highs", secondary="cbc", timeout_seconds=5)
            assert accepted
        else:
            assert item.mutation.repaired_ir.canonical_hash == parent.canonical_hash
