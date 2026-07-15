from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.config import load_config
from openor_synth.storage import JobStore
from openor_synth.workflow import PipelineTasks, WorkflowEngine


def main() -> None:
    parser = argparse.ArgumentParser(description="Submit verified IR records to the recoverable solver workflow.")
    parser.add_argument("--config", required=True)
    parser.add_argument("--records", required=True, help="JSONL records with ir or repaired_ir")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    config = load_config(args.config)
    records = [json.loads(line) for line in Path(args.records).read_text(encoding="utf-8").splitlines() if line]
    print(json.dumps({"records": len(records), "config_hash": config.config_hash, "dry_run": args.dry_run}, ensure_ascii=False))
    if args.dry_run:
        return
    store = JobStore(config.run.state_db)
    tasks = PipelineTasks(config, store)
    engine = WorkflowEngine(store, config.config_hash)
    try:
        results = []
        for record in records:
            candidate_id, lineage_id, input_hash = tasks.submit(record)
            store.register_candidate(candidate_id, lineage_id, config.config_hash, state="INSTANCE_BUILT", input_hash=input_hash)
            results.append(asdict(engine.run(candidate_id, tasks.stages())))
    finally:
        store.close()
    print(json.dumps({"results": results}, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
