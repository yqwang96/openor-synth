from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.experiments import summarize_evaluations


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize strict semantic evaluation results by method.")
    parser.add_argument("--results", required=True, help="JSONL with method, passed, and target_tokens")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    records = [json.loads(line) for line in Path(args.results).read_text(encoding="utf-8").splitlines() if line]
    summary = summarize_evaluations(records)
    Path(args.output).write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
