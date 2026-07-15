from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field

from openor_synth.ir import InstanceIR
from openor_synth.llm import OpenAICompatibleClient, StructuredCompletionResult, complete_structured


class RenderedProblem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=1)
    bindings: dict[str, str]


class Renderer:
    prompt_id = "renderer/v1"

    def __init__(self, client: OpenAICompatibleClient) -> None:
        self.client = client

    def render(self, ir: InstanceIR, view_type: str = "prose", max_schema_repairs: int = 0) -> RenderedProblem:
        return self.render_with_audit(ir, view_type, max_schema_repairs).value  # type: ignore[return-value]

    def render_with_audit(self, ir: InstanceIR, view_type: str, max_schema_repairs: int) -> StructuredCompletionResult:
        return complete_structured(
            self.client,
            [
                {"role": "system", "content": "Render the verified optimization IR as a business problem. Output JSON only; never add facts."},
                {"role": "user", "content": json.dumps({"view_type": view_type, "ir": ir.model_dump(mode="json")}, ensure_ascii=False)},
            ],
            RenderedProblem,
            max_schema_repairs,
        )
