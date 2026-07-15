from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from openor_synth.hashing import sha256_json
from openor_synth.training import TokenBudgetSampler


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a target-token-budgeted LoRA SFT run.")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--target-tokens-per-batch", type=int, default=65536)
    parser.add_argument("--max-target-tokens", type=int, required=True)
    parser.add_argument("--base-model", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    records = [json.loads(line) for line in Path(args.dataset).read_text(encoding="utf-8").splitlines() if line]
    sampler = TokenBudgetSampler(records, args.target_tokens_per_batch)
    selected = []
    total = 0
    for batch in sampler.batches():
        if total + batch.target_tokens > args.max_target_tokens and selected:
            break
        selected.extend(batch.records)
        total += batch.target_tokens
    manifest = {"base_model": args.base_model, "dataset_sha256": sha256_json(selected), "selected_records": len(selected), "target_tokens": total, "target_tokens_per_batch": args.target_tokens_per_batch, "lora": {"rank": 64, "alpha": 128, "dropout": 0.05}}
    print(json.dumps(manifest, ensure_ascii=False, sort_keys=True))
    if args.dry_run:
        return
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "training_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output / "selected_train.jsonl").write_text("".join(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in selected), encoding="utf-8")
    raise SystemExit("Training manifest prepared. Install the project-specific Transformers/PEFT runtime before launching distributed LoRA training.")


if __name__ == "__main__":
    main()
