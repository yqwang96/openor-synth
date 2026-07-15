from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.curation import curate_records
from openor_synth.hashing import sha256_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Filter a generation manifest into verified training records.")
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run_dir, output_dir = Path(args.run_dir), Path(args.output)
    entries = [json.loads(line) for line in (run_dir / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if line]
    records = [json.loads(Path(entry["artifact_path"]).read_text(encoding="utf-8")) for entry in entries]
    accepted, rejected = curate_records(records)
    report = {"input": len(records), "accepted": len(accepted), "rejected": len(rejected), "manifest_sha256": sha256_json(accepted)}
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    if args.dry_run:
        return
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "records.jsonl").write_text("".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in accepted), encoding="utf-8")
    (output_dir / "rejected.jsonl").write_text("".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in rejected), encoding="utf-8")
    (output_dir / "manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
