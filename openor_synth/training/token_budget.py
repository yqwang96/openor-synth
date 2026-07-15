from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass


def count_target_tokens(record: dict) -> int:
    """Deterministic tokenizer-independent proxy for assistant target tokens."""
    targets = [message["content"] for message in record.get("messages", []) if message.get("role") == "assistant"]
    return sum(len(re.findall(r"\w+|[^\s\w]", target, flags=re.UNICODE)) for target in targets)


@dataclass(frozen=True)
class TokenBatch:
    records: tuple[dict, ...]
    target_tokens: int


class TokenBudgetSampler:
    def __init__(self, records: Iterable[dict], budget: int) -> None:
        if budget <= 0:
            raise ValueError("budget must be positive")
        self.records = tuple(records)
        self.budget = budget

    def batches(self) -> tuple[TokenBatch, ...]:
        batches: list[TokenBatch] = []
        current: list[dict] = []
        current_tokens = 0
        for record in self.records:
            tokens = count_target_tokens(record)
            if tokens == 0:
                continue
            if current and current_tokens + tokens > self.budget:
                batches.append(TokenBatch(tuple(current), current_tokens))
                current, current_tokens = [], 0
            current.append(record)
            current_tokens += tokens
        if current:
            batches.append(TokenBatch(tuple(current), current_tokens))
        return tuple(batches)

    @property
    def total_target_tokens(self) -> int:
        return sum(count_target_tokens(record) for record in self.records)
