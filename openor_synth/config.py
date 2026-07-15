from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, field_validator

from openor_synth.hashing import sha256_json


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RunConfig(StrictModel):
    mode: Literal["pilot", "publication"]
    seed: int
    artifact_root: Path
    state_db: Path


class SolverConfig(StrictModel):
    backend: Literal["cbc", "highs"]
    timeout_seconds: PositiveFloat


class Tolerances(StrictModel):
    absolute: PositiveFloat = 1e-6
    relative: PositiveFloat = 1e-6
    integrality: PositiveFloat = 1e-6


class SolversConfig(StrictModel):
    primary: SolverConfig
    secondary: SolverConfig
    tolerances: Tolerances = Field(default_factory=Tolerances)


class GenerationConfig(StrictModel):
    families: tuple[str, ...]
    difficulty_quota: dict[str, float]
    views_per_instance: int = Field(gt=0)
    max_schema_repairs: int = Field(ge=0)
    max_semantic_repairs: int = Field(ge=0)
    require_dual_solver: bool
    require_roundtrip: bool

    @field_validator("difficulty_quota")
    @classmethod
    def validate_quota(cls, value: dict[str, float]) -> dict[str, float]:
        if not value or any(weight < 0 for weight in value.values()) or abs(sum(value.values()) - 1.0) > 1e-9:
            raise ValueError("difficulty_quota must be non-empty, non-negative, and sum to 1")
        return value


class MutationConfig(StrictModel):
    parameter_operators: tuple[str, ...] = ("relax_capacity_rhs", "rescale_objective")
    structural_operators: tuple[str, ...] = ("integerize_variable", "add_activation_link")
    negative_operators: tuple[str, ...] = ("flip_objective_sense", "flip_constraint_sense", "replace_constraint_rhs")

    @field_validator("parameter_operators", "structural_operators", "negative_operators")
    @classmethod
    def validate_unique_operator_names(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("mutation operator names must be unique within a group")
        return value


class ModelServiceConfig(StrictModel):
    base_url: str
    model: str
    revision: str | None = None
    api_key_env: str | None = None
    temperature: float = Field(ge=0, le=2)
    timeout_seconds: PositiveFloat = 120


class ModelsConfig(StrictModel):
    renderer: ModelServiceConfig
    reconstructor: ModelServiceConfig
    critic: ModelServiceConfig


class CurationConfig(StrictModel):
    require_complete_license: bool
    require_explicit_lineage: bool
    max_constraint_violation: PositiveFloat
    max_integrality_violation: PositiveFloat


class AppConfig(StrictModel):
    run: RunConfig
    solvers: SolversConfig
    generation: GenerationConfig
    mutations: MutationConfig = Field(default_factory=MutationConfig)
    models: ModelsConfig | None = None
    curation: CurationConfig

    @property
    def config_hash(self) -> str:
        return sha256_json(self.model_dump(mode="json"))


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Configuration at {config_path} must be a YAML mapping")
    return AppConfig.model_validate(payload)
