from __future__ import annotations

from typing import Any

from openor_synth.ir.models import InstanceIR


def canonicalize_ir(ir: InstanceIR) -> dict[str, Any]:
    """Return the stable JSON representation used for equality and hashing.

    The source Pydantic model is immutable, so this function always returns a
    detached plain dictionary that callers may safely serialize or diff.
    """
    payload = ir.model_dump(mode="json")
    payload["variables"] = sorted(payload["variables"], key=lambda item: item["name"])
    payload["constraints"] = sorted(
        payload["constraints"],
        key=lambda item: (item["sense"], item["rhs"], tuple(sorted(item["expression"]["terms"].items())), item["name"]),
    )
    expressions = [payload["objective"]["expression"], *(item["expression"] for item in payload["constraints"])]
    for expression in expressions:
        expression["terms"] = dict(sorted(expression["terms"].items()))
    return payload
