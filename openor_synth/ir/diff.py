from __future__ import annotations

from typing import Any

from openor_synth.ir.canonicalize import canonicalize_ir
from openor_synth.ir.models import InstanceIR


def json_diff(before: Any, after: Any, path: str = "") -> list[dict[str, Any]]:
    """Return a deterministic, RFC-6902-compatible subset of JSON Patch."""
    if isinstance(before, dict) and isinstance(after, dict):
        patch: list[dict[str, Any]] = []
        for key in sorted(set(before) - set(after)):
            patch.append({"op": "remove", "path": f"{path}/{_escape(key)}"})
        for key in sorted(set(after) - set(before)):
            patch.append({"op": "add", "path": f"{path}/{_escape(key)}", "value": after[key]})
        for key in sorted(set(before) & set(after)):
            patch.extend(json_diff(before[key], after[key], f"{path}/{_escape(key)}"))
        return patch
    if isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            return [{"op": "replace", "path": path or "/", "value": after}]
        patch: list[dict[str, Any]] = []
        for index, (before_item, after_item) in enumerate(zip(before, after, strict=True)):
            patch.extend(json_diff(before_item, after_item, f"{path}/{index}"))
        return patch
    if before != after:
        return [{"op": "replace", "path": path or "/", "value": after}]
    return []


def ir_diff(before: InstanceIR, after: InstanceIR) -> list[dict[str, Any]]:
    return json_diff(canonicalize_ir(before), canonicalize_ir(after))


def _escape(segment: str) -> str:
    return segment.replace("~", "~0").replace("/", "~1")
