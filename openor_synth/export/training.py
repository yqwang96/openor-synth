from __future__ import annotations

import json


def export_records(records: list[dict], export_format: str) -> tuple[list[dict], list[dict]]:
    exported: list[dict] = []
    skipped: list[dict] = []
    for record in records:
        question = record.get("question")
        if not question:
            skipped.append({"record_id": record.get("record_id"), "reason": "missing_question"})
            continue
        if export_format in {"nl_to_ir", "nl_table_to_ir"}:
            if "ir" not in record:
                skipped.append({"record_id": record.get("record_id"), "reason": "missing_gold_ir"})
                continue
            exported.append({"messages": [{"role": "system", "content": "Convert the OR problem into the required JSON IR."}, {"role": "user", "content": question}, {"role": "assistant", "content": json.dumps(record["ir"], ensure_ascii=False, sort_keys=True)}], "record_id": record["record_id"], "task_type": export_format, "verified": True})
        elif export_format == "diagnose_and_repair":
            if "corrupted_ir" not in record or "repair_patch" not in record:
                skipped.append({"record_id": record.get("record_id"), "reason": "missing_repair_fields"})
                continue
            exported.append({"messages": [{"role": "system", "content": "Diagnose the optimization-model error and return a JSON Patch."}, {"role": "user", "content": json.dumps({"problem": question, "corrupted_ir": record["corrupted_ir"]}, ensure_ascii=False)}, {"role": "assistant", "content": json.dumps({"diagnosis_labels": record.get("corruption", {}).get("expected_diagnosis_labels", []), "patch": record["repair_patch"]}, ensure_ascii=False, sort_keys=True)}], "record_id": record["record_id"], "task_type": export_format, "verified": True})
        elif export_format == "agent":
            if "ir" not in record:
                skipped.append({"record_id": record.get("record_id"), "reason": "missing_gold_ir"})
                continue
            exported.append({"messages": [{"role": "user", "content": question}, {"role": "assistant", "content": json.dumps({"action": "formulate", "ir": record["ir"]}, ensure_ascii=False, sort_keys=True)}], "record_id": record["record_id"], "task_type": "solver_interaction", "verified": True})
        else:
            raise ValueError(f"unsupported export format: {export_format}")
    return exported, skipped
