from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.export import export_records


def main() -> None:
    parser = argparse.ArgumentParser(description="Export split records into SFT or agent-training JSONL.")
    parser.add_argument("--dataset-dir", required=True)
    parser.add_argument("--split", choices=("train", "validation", "heldout"), default="train")
    parser.add_argument("--format", choices=("nl_to_ir", "nl_table_to_ir", "diagnose_and_repair", "agent"), required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    records = [json.loads(line) for line in (Path(args.dataset_dir) / f"{args.split}.jsonl").read_text(encoding="utf-8").splitlines() if line]
    exported, skipped = export_records(records, args.format)
    print(json.dumps({"input": len(records), "exported": len(exported), "skipped": len(skipped)}, ensure_ascii=False))
    if not args.dry_run:
        Path(args.output).write_text("".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in exported), encoding="utf-8")
        Path(f"{args.output}.skipped.jsonl").write_text("".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in skipped), encoding="utf-8")


if __name__ == "__main__":
    main()
