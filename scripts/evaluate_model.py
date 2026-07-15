from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.evaluation import evaluate_strict_semantics
from openor_synth.ir import InstanceIR


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate candidate IR predictions with strict semantic pass@1.")
    parser.add_argument("--predictions", required=True, help="JSONL with record_id, candidate_ir, reference_ir")
    parser.add_argument("--output", required=True)
    parser.add_argument("--timeout-seconds", type=float, default=30)
    args = parser.parse_args()
    results = []
    for line in Path(args.predictions).read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        item = json.loads(line)
        result = evaluate_strict_semantics(InstanceIR.model_validate(item["candidate_ir"]), InstanceIR.model_validate(item["reference_ir"]), timeout_seconds=args.timeout_seconds)
        results.append({"record_id": item["record_id"], **result.to_dict()})
    summary = {"count": len(results), "strict_pass_at_1": sum(item["passed"] for item in results) / len(results) if results else 0.0}
    Path(args.output).write_text("".join(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n" for item in results), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
