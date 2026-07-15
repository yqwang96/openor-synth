from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.curation import audit_splits, dataset_manifest, governance_filter, split_records


def main() -> None:
    parser = argparse.ArgumentParser(description="License-filter, deduplicate, and split verified OpenOR-Synth records.")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    records = [json.loads(line) for line in Path(args.dataset).read_text(encoding="utf-8").splitlines() if line]
    kept, rejected = governance_filter(records)
    splits = split_records(kept, args.seed)
    audit, manifest = audit_splits(splits), dataset_manifest(splits)
    print(json.dumps({"input": len(records), "kept": len(kept), "rejected": len(rejected), "audit": audit, "manifest": manifest}, ensure_ascii=False, sort_keys=True))
    if args.dry_run:
        return
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    for name, split in splits.items():
        (output / f"{name}.jsonl").write_text("".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in split), encoding="utf-8")
    (output / "governance_rejected.jsonl").write_text("".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in rejected), encoding="utf-8")
    (output / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
