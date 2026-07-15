from random import Random

from openor_synth.templates import KnapsackTemplate, instantiate
from openor_synth.workflow import expand


def test_binary_only_templates_skip_inapplicable_continuous_variable_operators():
    parent = instantiate(KnapsackTemplate(), Random(17), "easy").ir
    expansions = expand(
        parent,
        parameter_operators=("relax_capacity_rhs",),
        structural_operators=("integerize_variable", "add_activation_link"),
        negative_operators=(),
    )
    assert [item.mutation.operator for item in expansions] == ["relax_capacity_rhs"]
