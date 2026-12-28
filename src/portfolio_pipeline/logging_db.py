from __future__ import annotations

import json
import sqlite3
import sys
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path


class RunLogger:
    def __init__(self, database_path: Path, run_id: str | None = None) -> None:
        self.database_path = database_path
        self.run_id = run_id or uuid.uuid4().hex[:12]
        self._lock = threading.Lock()
        database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    occurred_at TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    severity TEXT NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'ERROR')),
                    event TEXT NOT NULL,
                    message TEXT NOT NULL,
                    entity_type TEXT,
                    entity_id TEXT,
                    details_json TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_logs_run_time ON logs(run_id, occurred_at)"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    def log(
        self,
        severity: str,
        event: str,
        message: str,
        *,
        entity_type: str | None = None,
        entity_id: str | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        level = severity.upper()
        if level not in {"INFO", "WARNING", "ERROR"}:
            raise ValueError(f"Unsupported log severity: {severity}")
        occurred_at = datetime.now(UTC).isoformat(timespec="seconds")
        suffix = f" [{entity_type}:{entity_id}]" if entity_type and entity_id else ""
        # One event is mirrored to both sinks, keeping local and Actions output aligned.
        line = f"{occurred_at} {level:<7} {event}{suffix} - {message}"
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        line = line.encode(encoding, errors="backslashreplace").decode(encoding)
        print(line, flush=True)
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO logs (
                    occurred_at, run_id, severity, event, message,
                    entity_type, entity_id, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    occurred_at,
                    self.run_id,
                    level,
                    event,
                    message,
                    entity_type,
                    entity_id,
                    json.dumps(details, ensure_ascii=False, sort_keys=True) if details else None,
                ),
            )

    def info(self, event: str, message: str, **kwargs: object) -> None:
        self.log("INFO", event, message, **kwargs)  # type: ignore[arg-type]

    def warning(self, event: str, message: str, **kwargs: object) -> None:
        self.log("WARNING", event, message, **kwargs)  # type: ignore[arg-type]

    def error(self, event: str, message: str, **kwargs: object) -> None:
        self.log("ERROR", event, message, **kwargs)  # type: ignore[arg-type]
