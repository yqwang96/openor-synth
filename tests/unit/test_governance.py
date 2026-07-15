from random import Random

from openor_synth.curation import audit_splits, governance_filter, split_records
from openor_synth.export import export_records
from openor_synth.mutations import integerize_variable
from openor_synth.templates import KnapsackTemplate, ProductionTemplate, TransportationTemplate, instantiate


def _record(ir, record_id, question="A verified optimization problem"):
    return {"record_id": record_id, "lineage_id": ir.lineage_id, "accepted": True, "state": "ACCEPTED", "ir": ir.model_dump(mode="json"), "question": question}


def test_connected_template_lineage_split_has_no_leakage_and_all_splits():
    production = instantiate(ProductionTemplate(), Random(1), "easy").ir
    child = integerize_variable(production, "make_0").child
    transportation = instantiate(TransportationTemplate(), Random(2), "easy").ir
    third = instantiate(KnapsackTemplate(), Random(3), "medium").ir
    splits = split_records([_record(production, "p"), _record(child, "child"), _record(transportation, "t"), _record(third, "p2")])
    audit = audit_splits(splits)
    assert all(not values["template_overlap"] and not values["lineage_overlap"] for values in audit["overlaps"].values())
    assert all(audit["counts"][name] > 0 for name in ("train", "validation", "heldout"))


def test_governance_rejects_unknown_license_and_export_requires_question():
    ir = instantiate(ProductionTemplate(), Random(1), "easy").ir
    unknown = _record(ir, "unknown")
    unknown["ir"]["provenance"]["seed_source"] = "unknown"
    kept, rejected = governance_filter([unknown])
    assert not kept and rejected[0]["reason"] == "license_not_redistributable"
    exported, skipped = export_records([_record(ir, "known")], "nl_to_ir")
    assert len(exported) == 1 and not skipped
