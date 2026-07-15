from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass(frozen=True)
class CandidateRecord:
    candidate_id: str
    lineage_id: str
    state: str
    config_hash: str
    input_hash: str | None
    error_code: str | None
    retry_count: int


@dataclass(frozen=True)
class StageAttempt:
    idempotency_key: str
    candidate_id: str
    stage: str
    status: str
    error_code: str | None
    artifact_hash: str | None


class JobStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS candidates (candidate_id TEXT PRIMARY KEY, lineage_id TEXT NOT NULL, state TEXT NOT NULL, config_hash TEXT NOT NULL)"
        )
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS stage_attempts (idempotency_key TEXT PRIMARY KEY, candidate_id TEXT NOT NULL, stage TEXT NOT NULL, status TEXT NOT NULL)"
        )
        self._ensure_column("candidates", "input_hash", "TEXT")
        self._ensure_column("candidates", "error_code", "TEXT")
        self._ensure_column("candidates", "retry_count", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("candidates", "created_at", "TEXT")
        self._ensure_column("candidates", "updated_at", "TEXT")
        self._ensure_column("stage_attempts", "error_code", "TEXT")
        self._ensure_column("stage_attempts", "artifact_hash", "TEXT")
        self._ensure_column("stage_attempts", "started_at", "TEXT")
        self._ensure_column("stage_attempts", "finished_at", "TEXT")
        self.connection.commit()

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        columns = {row["name"] for row in self.connection.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            self.connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def register_candidate(
        self, candidate_id: str, lineage_id: str, config_hash: str, state: str = "SEED_REGISTERED", input_hash: str | None = None
    ) -> bool:
        now = _now()
        cursor = self.connection.execute(
            "INSERT OR IGNORE INTO candidates(candidate_id, lineage_id, state, config_hash, input_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (candidate_id, lineage_id, state, config_hash, input_hash, now, now),
        )
        self.connection.commit()
        return cursor.rowcount == 1

    def get_candidate(self, candidate_id: str) -> CandidateRecord:
        row = self.connection.execute("SELECT candidate_id, lineage_id, state, config_hash, input_hash, error_code, retry_count FROM candidates WHERE candidate_id = ?", (candidate_id,)).fetchone()
        if row is None:
            raise KeyError(f"unknown candidate: {candidate_id}")
        return CandidateRecord(**dict(row))

    def set_state(self, candidate_id: str, state: str, error_code: str | None = None, increment_retry: bool = False) -> None:
        cursor = self.connection.execute(
            "UPDATE candidates SET state = ?, error_code = ?, retry_count = retry_count + ?, updated_at = ? WHERE candidate_id = ?",
            (state, error_code, int(increment_retry), _now(), candidate_id),
        )
        if cursor.rowcount != 1:
            raise KeyError(f"unknown candidate: {candidate_id}")
        self.connection.commit()

    def start_stage(self, candidate_id: str, stage: str, idempotency_key: str) -> bool:
        cursor = self.connection.execute(
            "INSERT OR IGNORE INTO stage_attempts(idempotency_key, candidate_id, stage, status, started_at) VALUES (?, ?, ?, 'RUNNING', ?)",
            (idempotency_key, candidate_id, stage, _now()),
        )
        if cursor.rowcount == 0:
            previous = self.get_stage_attempt(idempotency_key)
            if previous is not None and previous.status == "RETRYABLE_ERROR":
                self.connection.execute(
                    "UPDATE stage_attempts SET status = 'RUNNING', error_code = NULL, started_at = ?, finished_at = NULL WHERE idempotency_key = ?",
                    (_now(), idempotency_key),
                )
                self.connection.commit()
                return True
        self.connection.commit()
        return cursor.rowcount == 1

    def finish_stage(self, idempotency_key: str, status: str, artifact_hash: str | None = None, error_code: str | None = None) -> None:
        cursor = self.connection.execute(
            "UPDATE stage_attempts SET status = ?, artifact_hash = ?, error_code = ?, finished_at = ? WHERE idempotency_key = ?",
            (status, artifact_hash, error_code, _now(), idempotency_key),
        )
        if cursor.rowcount != 1:
            raise KeyError(f"unknown stage attempt: {idempotency_key}")
        self.connection.commit()

    def get_stage_attempt(self, idempotency_key: str) -> StageAttempt | None:
        row = self.connection.execute("SELECT idempotency_key, candidate_id, stage, status, error_code, artifact_hash FROM stage_attempts WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        return StageAttempt(**dict(row)) if row is not None else None

    def get_candidate_stage(self, candidate_id: str, stage: str) -> StageAttempt:
        row = self.connection.execute(
            "SELECT idempotency_key, candidate_id, stage, status, error_code, artifact_hash FROM stage_attempts WHERE candidate_id = ? AND stage = ? AND status = 'SUCCEEDED' ORDER BY finished_at DESC LIMIT 1",
            (candidate_id, stage),
        ).fetchone()
        if row is None:
            raise KeyError(f"no successful {stage} attempt for candidate: {candidate_id}")
        return StageAttempt(**dict(row))

    def list_candidates(self, states: tuple[str, ...]) -> list[CandidateRecord]:
        placeholders = ", ".join("?" for _ in states)
        rows = self.connection.execute(
            f"SELECT candidate_id, lineage_id, state, config_hash, input_hash, error_code, retry_count FROM candidates WHERE state IN ({placeholders}) ORDER BY candidate_id",
            states,
        ).fetchall()
        return [CandidateRecord(**dict(row)) for row in rows]

    def close(self) -> None:
        self.connection.close()


def _now() -> str:
    return datetime.now(UTC).isoformat()
