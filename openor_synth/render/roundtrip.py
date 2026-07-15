from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from openor_synth.ir import InstanceIR
from openor_synth.ir.diff import json_diff
from openor_synth.llm import OpenAICompatibleClient, StructuredCompletionResult, complete_structured


class ReconstructionResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ir: dict

    def as_ir(self) -> InstanceIR:
        return InstanceIR.model_validate(self.ir)


class Reconstructor:
    prompt_id = "reconstructor/v1"

    def __init__(self, client: OpenAICompatibleClient) -> None:
        self.client = client

    def reconstruct(self, text: str, max_schema_repairs: int = 0) -> ReconstructionResult:
        return self.reconstruct_with_audit(text, max_schema_repairs).value  # type: ignore[return-value]

    def reconstruct_with_audit(self, text: str, max_schema_repairs: int) -> StructuredCompletionResult:
        return complete_structured(
            self.client,
            [
                {"role": "system", "content": "Convert the optimization problem into canonical InstanceIR JSON. Output JSON only with key ir."},
                {"role": "user", "content": text},
            ],
            ReconstructionResult,
            max_schema_repairs,
        )


class RoundtripReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    passed: bool
    differences: tuple[dict, ...]


def verify_roundtrip(reference: InstanceIR, reconstructed: InstanceIR) -> RoundtripReport:
    differences = tuple(json_diff(_semantic_payload(reference), _semantic_payload(reconstructed)))
    return RoundtripReport(passed=not differences, differences=differences)


def _semantic_payload(ir: InstanceIR) -> dict:
    payload = ir.canonical_payload()
    for key in ("problem_id", "lineage_id", "template_id", "semantic", "provenance"):
        payload.pop(key)
    return payload
