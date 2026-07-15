from copy import deepcopy
from random import Random

from openor_synth.curation import curate_records
from openor_synth.mutations import flip_constraint_sense
from openor_synth.templates import ProductionTemplate, instantiate


def _positive_record() -> dict:
    ir = instantiate(ProductionTemplate(), Random(42), "easy").ir
    return {
        "record_id": "positive-1",
        "lineage_id": ir.lineage_id,
        "accepted": True,
        "state": "ACCEPTED",
        "ir": ir.model_dump(mode="json"),
    }


def test_curation_rejects_unaccepted_and_duplicate_ir_records():
    valid = _positive_record()
    rejected_state = deepcopy(valid)
    rejected_state["record_id"] = "rejected-state"
    rejected_state["accepted"] = False
    rejected_state["state"] = "REJECTED"
    duplicate = deepcopy(valid)
    duplicate["record_id"] = "duplicate"
    accepted, rejected = curate_records([valid, rejected_state, duplicate])
    assert [record["record_id"] for record in accepted] == ["positive-1"]
    assert {item["reasons"][0] for item in rejected} == {"generation_not_accepted", "duplicate_canonical_ir"}


def test_curation_accepts_repair_only_when_patch_restores_gold_hash():
    gold = instantiate(ProductionTemplate(), Random(42), "easy").ir
    corruption = flip_constraint_sense(gold, 0)
    record = {
        "record_id": "repair-1",
        "lineage_id": gold.lineage_id,
        "task_type": "diagnose_and_repair",
        "accepted": True,
        "state": "ACCEPTED",
        "corrupted_ir": corruption.corrupted_ir.model_dump(mode="json"),
        "repaired_ir": gold.model_dump(mode="json"),
        "repair_patch": list(corruption.repair_patch),
    }
    accepted, rejected = curate_records([record])
    assert accepted == [record]
    assert not rejected
