from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from openor_synth.hashing import sha256_json
from openor_synth.ir import InstanceIR


@dataclass(frozen=True)
class LicenseRecord:
    source: str
    license: str
    redistribution_allowed: bool


class LicenseRegistry:
    def __init__(self, records: Iterable[LicenseRecord]) -> None:
        self.records = {record.source: record for record in records}

    def allows(self, source: str) -> bool:
        record = self.records.get(source)
        return record is not None and record.redistribution_allowed


DEFAULT_LICENSE_REGISTRY = LicenseRegistry((LicenseRecord("programmatic", "project-authored", True),))


def record_ir(record: dict) -> InstanceIR:
    return InstanceIR.model_validate(record.get("ir") or record["repaired_ir"])


def governance_filter(records: Iterable[dict], registry: LicenseRegistry = DEFAULT_LICENSE_REGISTRY) -> tuple[list[dict], list[dict]]:
    kept: list[dict] = []
    rejected: list[dict] = []
    seen_ir: set[str] = set()
    seen_text: set[str] = set()
    for record in records:
        ir = record_ir(record)
        source = ir.provenance.get("seed_source", "unknown")
        reason = None
        fingerprint = None
        if not registry.allows(source):
            reason = "license_not_redistributable"
        elif ir.canonical_hash in seen_ir:
            reason = "duplicate_canonical_ir"
        else:
            fingerprint = text_fingerprint(record.get("question", ""))
            if fingerprint and fingerprint in seen_text:
                reason = "duplicate_text_fingerprint"
        if reason:
            rejected.append({"record_id": record.get("record_id"), "reason": reason, "record": record})
            continue
        kept.append(record)
        seen_ir.add(ir.canonical_hash)
        if fingerprint:
            seen_text.add(fingerprint)
    return kept, rejected


def split_records(records: Iterable[dict], seed: int = 42) -> dict[str, list[dict]]:
    """Split connected template/lineage components, preventing either type of leakage."""
    materialized = list(records)
    parent: dict[str, str] = {}

    def find(item: str) -> str:
        parent.setdefault(item, item)
        if parent[item] != item:
            parent[item] = find(parent[item])
        return parent[item]

    def union(left: str, right: str) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for record in materialized:
        ir = record_ir(record)
        union(f"template:{ir.template_id}", f"lineage:{record['lineage_id']}")
    groups: dict[str, list[dict]] = defaultdict(list)
    for record in materialized:
        ir = record_ir(record)
        groups[find(f"template:{ir.template_id}")].append(record)
    split_map: dict[str, list[dict]] = {"train": [], "validation": [], "heldout": []}
    ordered_groups = sorted(groups.items(), key=lambda item: hashlib.sha256(f"{seed}:{item[0]}".encode()).hexdigest())
    group_count = len(ordered_groups)
    heldout_count = max(1, round(group_count * 0.1)) if group_count >= 3 else 0
    validation_count = max(1, round(group_count * 0.1)) if group_count >= 3 else 0
    for index, (component_id, group) in enumerate(ordered_groups):
        split = "heldout" if index < heldout_count else "validation" if index < heldout_count + validation_count else "train"
        for record in group:
            copied = dict(record)
            copied["split"] = split
            copied["split_group_id"] = component_id
            split_map[split].append(copied)
    return split_map


def audit_splits(splits: dict[str, list[dict]]) -> dict:
    template_sets = {name: {record_ir(record).template_id for record in records} for name, records in splits.items()}
    lineage_sets = {name: {record["lineage_id"] for record in records} for name, records in splits.items()}
    overlaps = {}
    names = tuple(splits)
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            overlaps[f"{left}__{right}"] = {
                "template_overlap": sorted(template_sets[left] & template_sets[right]),
                "lineage_overlap": sorted(lineage_sets[left] & lineage_sets[right]),
            }
    return {"counts": {name: len(records) for name, records in splits.items()}, "overlaps": overlaps}


def dataset_manifest(splits: dict[str, list[dict]], config_hash: str | None = None) -> dict:
    payload = {name: records for name, records in sorted(splits.items())}
    return {"dataset_sha256": sha256_json(payload), "split_hashes": {name: sha256_json(records) for name, records in sorted(splits.items())}, "record_counts": {name: len(records) for name, records in splits.items()}, "config_hash": config_hash}


def text_fingerprint(text: str) -> str | None:
    normalized = re.sub(r"\d+(?:\.\d+)?", "<NUM>", text.lower())
    normalized = " ".join(normalized.split())
    return sha256_json(normalized) if normalized else None
