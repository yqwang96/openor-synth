from __future__ import annotations

from collections.abc import Iterable
from copy import deepcopy

from openor_synth.ir import InstanceIR, lint_ir


def curate_records(records: Iterable[dict]) -> tuple[list[dict], list[dict]]:
    """Return accepted records and explicit rejection reports from a run manifest."""
    accepted: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()
    seen_record_ids: set[str] = set()
    for record in records:
        reasons = _validate_record(record, seen_hashes, seen_record_ids)
        if reasons:
            rejected.append({"record_id": record.get("record_id"), "state": "REJECTED", "reasons": reasons, "record": record})
        else:
            accepted.append(record)
            seen_record_ids.add(record["record_id"])
            if record.get("task_type") != "diagnose_and_repair":
                seen_hashes.add(InstanceIR.model_validate(record["ir"]).canonical_hash)
    return accepted, rejected


def _validate_record(record: dict, seen_hashes: set[str], seen_record_ids: set[str]) -> list[str]:
    reasons: list[str] = []
    if record.get("state") != "ACCEPTED" or record.get("accepted") is not True:
        reasons.append("generation_not_accepted")
    if not record.get("record_id") or record["record_id"] in seen_record_ids:
        reasons.append("missing_or_duplicate_record_id")
    if not record.get("lineage_id"):
        reasons.append("missing_lineage_id")
    if record.get("task_type") == "diagnose_and_repair":
        reasons.extend(_validate_repair(record))
        return reasons
    try:
        ir = InstanceIR.model_validate(record["ir"])
    except (KeyError, ValueError):
        return [*reasons, "invalid_ir"]
    if ir.lineage_id != record["lineage_id"]:
        reasons.append("lineage_mismatch")
    if lint_ir(ir):
        reasons.append("ir_lint_failed")
    if ir.canonical_hash in seen_hashes:
        reasons.append("duplicate_canonical_ir")
    return reasons


def _validate_repair(record: dict) -> list[str]:
    try:
        corrupted = InstanceIR.model_validate(record["corrupted_ir"])
        repaired = InstanceIR.model_validate(record["repaired_ir"])
        patched = _apply_patch(corrupted, record["repair_patch"])
    except (KeyError, ValueError, TypeError):
        return ["invalid_repair_payload"]
    reasons: list[str] = []
    if corrupted.canonical_hash == repaired.canonical_hash:
        reasons.append("corruption_is_semantically_identical")
    if patched.canonical_hash != repaired.canonical_hash:
        reasons.append("repair_patch_does_not_restore_gold")
    if repaired.lineage_id != record["lineage_id"]:
        reasons.append("lineage_mismatch")
    if lint_ir(repaired):
        reasons.append("ir_lint_failed")
    return reasons


def _apply_patch(ir: InstanceIR, patch: list[dict] | tuple[dict, ...]) -> InstanceIR:
    document = deepcopy(ir.model_dump(mode="json"))
    for operation in patch:
        segments = operation["path"].lstrip("/").split("/")
        current = document
        for segment in segments[:-1]:
            current = current[int(segment)] if isinstance(current, list) else current[segment]
        key = segments[-1]
        if isinstance(current, list) and operation["op"] == "add":
            current.insert(int(key), operation["value"])
        elif isinstance(current, list):
            current[int(key)] = operation["value"]
        else:
            current[key] = operation["value"]
    return InstanceIR.model_validate(document)
