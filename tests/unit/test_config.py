from pathlib import Path

from openor_synth.config import load_config


def test_pilot_config_is_reproducible():
    path = Path("configs/generation_pilot.yaml")
    assert load_config(path).config_hash == load_config(path).config_hash
