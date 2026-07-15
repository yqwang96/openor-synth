from __future__ import annotations

import json
from typing import TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class StructuredOutputError(ValueError):
    pass


def parse_json_object(content: str, schema: type[T]) -> T:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError as error:
        raise StructuredOutputError(f"invalid JSON: {error.msg}") from error
    if not isinstance(payload, dict):
        raise StructuredOutputError("JSON output must be an object")
    try:
        return schema.model_validate(payload)
    except ValidationError as error:
        raise StructuredOutputError(error.json()) from error
