from random import Random

from openor_synth.mutations import (
    flip_constraint_sense,
    flip_objective_sense,
    integerize_variable,
    relax_discrete_domain,
    replace_constraint_rhs,
)
from openor_synth.templates import ProductionTemplate


def test_negative_operators_have_a_single_locatable_diff_and_restore_gold_hash():
    gold = ProductionTemplate().build_instance(ProductionTemplate().sample_parameters(Random(42), "easy")).ir
    for result in (flip_objective_sense(gold), flip_constraint_sense(gold, 0)):
        assert result.corrupted_ir.canonical_hash != gold.canonical_hash
        assert result.repaired_ir.canonical_hash == gold.canonical_hash
        assert len(result.changed_paths) == 1


def test_rhs_corruption_is_repairable():
    gold = ProductionTemplate().build_instance(ProductionTemplate().sample_parameters(Random(42), "easy")).ir
    result = replace_constraint_rhs(gold, 0, gold.constraints[0].rhs + 1)
    assert result.repaired_ir.canonical_hash == gold.canonical_hash


def test_discrete_domain_relaxation_is_repairable():
    gold = integerize_variable(
        ProductionTemplate().build_instance(ProductionTemplate().sample_parameters(Random(42), "easy")).ir, "make_0"
    ).child
    result = relax_discrete_domain(gold, "make_0")
    assert result.repaired_ir.canonical_hash == gold.canonical_hash
