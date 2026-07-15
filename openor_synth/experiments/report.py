from __future__ import annotations

from collections import defaultdict


def summarize_evaluations(records: list[dict]) -> dict:
    methods: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        methods[record["method"]].append(record)
    summary = {}
    for method, items in sorted(methods.items()):
        passes = [item["passed"] for item in items]
        tokens = [item.get("target_tokens", 0) for item in items]
        summary[method] = {
            "count": len(items),
            "strict_pass_at_1": sum(passes) / len(items) if items else 0.0,
            "target_tokens": sum(tokens),
            "strict_pass_per_million_target_tokens": (sum(passes) * 1_000_000 / sum(tokens)) if sum(tokens) else None,
        }
    return summary
