from pathlib import Path
from random import Random

from openor_synth.config import load_config
from openor_synth.solvers.verify import verify_dual_solver
from openor_synth.templates import default_registry, instantiate
from openor_synth.workflow import expand


def test_phase2_operator_quota_and_full_template_smoke():
    config = load_config(Path("configs/generation_pilot.yaml"))
    assert len(config.mutations.parameter_operators) >= 8
    assert len(config.mutations.structural_operators) >= 6
    assert len(config.mutations.negative_operators) >= 10
    registry = default_registry()
    assert len(registry.domains()) >= 8

    for index, template in enumerate(registry):
        parent = instantiate(template, Random(index), "easy").ir
        for item in expand(
            parent,
            parameter_operators=config.mutations.parameter_operators,
            structural_operators=config.mutations.structural_operators,
            negative_operators=config.mutations.negative_operators,
        ):
            if item.kind == "positive":
                accepted, _ = verify_dual_solver(item.child, primary="highs", secondary="cbc", timeout_seconds=5)
                assert accepted, item.mutation.operator
            else:
                assert item.mutation.repaired_ir.canonical_hash == parent.canonical_hash
