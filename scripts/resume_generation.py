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
    parser = argparse.ArgumentParser(description="Resume non-terminal OpenOR-Synth workflow candidates.")
    parser.add_argument("--config", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    config = load_config(args.config)
    store = JobStore(config.run.state_db)
    try:
        candidates = store.list_candidates(("INSTANCE_BUILT", "IR_VALIDATED", "PRIMARY_SOLVED", "CROSS_SOLVER_VERIFIED", "TEXT_RENDERED", "ROUNDTRIP_VERIFIED"))
        print(json.dumps({"pending": [asdict(candidate) for candidate in candidates], "dry_run": args.dry_run}, ensure_ascii=False))
        if not args.dry_run:
            engine, tasks = WorkflowEngine(store, config.config_hash), PipelineTasks(config, store)
            results = [asdict(engine.run(candidate.candidate_id, tasks.stages())) for candidate in candidates]
            print(json.dumps({"resumed": results}, ensure_ascii=False))
    finally:
        store.close()


if __name__ == "__main__":
    main()
