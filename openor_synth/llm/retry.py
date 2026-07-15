from __future__ import annotations

from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel

from openor_synth.llm.client import Completion, Message, OpenAICompatibleClient
from openor_synth.llm.structured_output import StructuredOutputError, parse_json_object

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class StructuredCompletionResult:
    value: BaseModel
    completions: tuple[Completion, ...]
    schema_repairs: int


class SchemaRetriesExhausted(StructuredOutputError):
    def __init__(self, message: str, completions: tuple[Completion, ...]) -> None:
        super().__init__(message)
        self.completions = completions


def complete_structured(
    client: OpenAICompatibleClient, messages: list[Message], schema: type[T], max_schema_repairs: int
) -> StructuredCompletionResult:
    attempts: list[Completion] = []
    retry_messages = list(messages)
    for repair_index in range(max_schema_repairs + 1):
        completion = client.complete(retry_messages, response_format={"type": "json_object"})
        attempts.append(completion)
        try:
            value = parse_json_object(completion.content, schema)
            return StructuredCompletionResult(value=value, completions=tuple(attempts), schema_repairs=repair_index)
        except StructuredOutputError as error:
            if repair_index == max_schema_repairs:
                raise SchemaRetriesExhausted(str(error), tuple(attempts)) from error
            retry_messages.append(
                {
                    "role": "user",
                    "content": f"Your previous output failed JSON schema validation: {error}. Return only a corrected JSON object.",
                }
            )
    raise AssertionError("unreachable")
