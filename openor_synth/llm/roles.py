from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field

from openor_synth.ir import InstanceIR
from openor_synth.llm.client import OpenAICompatibleClient
from openor_synth.llm.structured_output import parse_json_object


class RepairProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    diagnosis_labels: tuple[str, ...] = Field(min_length=1)
    explanation: str = Field(min_length=1)
    patch: tuple[dict, ...]


class CriticRepair:
    prompt_id = "critic_repair/v1"

    def __init__(self, client: OpenAICompatibleClient) -> None:
        self.client = client

    def diagnose_and_repair(self, problem_text: str, corrupted_ir: InstanceIR, solver_feedback: dict) -> RepairProposal:
        completion = self.client.complete(
            [
                {"role": "system", "content": "Diagnose the optimization-model error and return JSON only: diagnosis_labels, explanation, patch. Do not invent facts."},
                {"role": "user", "content": json.dumps({"problem": problem_text, "corrupted_ir": corrupted_ir.model_dump(mode="json"), "solver_feedback": solver_feedback}, ensure_ascii=False)},
            ],
            response_format={"type": "json_object"},
        )
        return parse_json_object(completion.content, RepairProposal)
