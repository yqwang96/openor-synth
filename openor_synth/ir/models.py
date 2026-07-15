from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from openor_synth.hashing import sha256_json

FiniteFloat = Annotated[float, Field(allow_inf_nan=False)]


class IRModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Variable(IRModel):
    name: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    variable_type: Literal["continuous", "integer", "binary"] = "continuous"
    lower_bound: FiniteFloat | None = None
    upper_bound: FiniteFloat | None = None

    @model_validator(mode="after")
    def validate_bounds(self) -> Variable:
        if self.lower_bound is not None and self.upper_bound is not None and self.lower_bound > self.upper_bound:
            raise ValueError("lower_bound must not exceed upper_bound")
        if self.variable_type == "binary" and (self.lower_bound not in (None, 0) or self.upper_bound not in (None, 1)):
            raise ValueError("binary bounds must be null, 0, or 1")
        return self


class LinearExpression(IRModel):
    terms: dict[str, FiniteFloat] = Field(default_factory=dict)
    constant: FiniteFloat = 0.0


class Objective(IRModel):
    sense: Literal["minimize", "maximize"]
    expression: LinearExpression


class Constraint(IRModel):
    name: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    expression: LinearExpression
    sense: Literal["<=", ">=", "=="]
    rhs: FiniteFloat


class InstanceIR(IRModel):
    schema_version: Literal["1.0"] = "1.0"
    problem_id: str = Field(min_length=1)
    lineage_id: str = Field(min_length=1)
    template_id: str = Field(min_length=1)
    problem_type: Literal["LP", "MILP"]
    variables: tuple[Variable, ...] = Field(min_length=1)
    objective: Objective
    constraints: tuple[Constraint, ...] = ()
    semantic: dict = Field(default_factory=dict)
    provenance: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_references(self) -> InstanceIR:
        names = [variable.name for variable in self.variables]
        if len(names) != len(set(names)):
            raise ValueError("variables must have unique names")
        constraint_names = [constraint.name for constraint in self.constraints]
        if len(constraint_names) != len(set(constraint_names)):
            raise ValueError("constraints must have unique names")
        referenced = set(self.objective.expression.terms)
        referenced.update(name for constraint in self.constraints for name in constraint.expression.terms)
        unknown = sorted(referenced - set(names))
        if unknown:
            raise ValueError(f"expressions reference undeclared variables: {', '.join(unknown)}")
        if self.problem_type == "LP" and any(v.variable_type != "continuous" for v in self.variables):
            raise ValueError("LP instances may only have continuous variables")
        return self

    def canonical_payload(self) -> dict:
        from openor_synth.ir.canonicalize import canonicalize_ir

        return canonicalize_ir(self)

    @property
    def canonical_hash(self) -> str:
        return sha256_json(self.canonical_payload())
