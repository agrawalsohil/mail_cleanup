"""SQLite record of every message THIS tool moved to Trash.

Purge only ever deletes ids present here (and only after the grace period), so the
tool can never permanently delete arbitrary mailbox content — only its own trash.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS trashed (
    id          TEXT PRIMARY KEY,
    thread_id   TEXT,
    sender      TEXT,
    subject     TEXT,
    reason      TEXT,
    trashed_at  TEXT NOT NULL,   -- ISO-8601 UTC
    purged      INTEGER NOT NULL DEFAULT 0,
    purged_at   TEXT
);
"""


@dataclass
class TrashedRow:
    id: str
    thread_id: str
    sender: str
    subject: str
    reason: str
    trashed_at: datetime


def _now() -> datetime:
    return datetime.now(timezone.utc)


class StateStore:
    """Connection-per-instance store; safe to construct per command run."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    @contextmanager
    def _tx(self):
        try:
            yield
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def record_trashed(self, rows: list[TrashedRow]) -> int:
        """Upsert trashed messages. Re-trashing resets purged flag and timestamp."""
        if not rows:
            return 0
        with self._tx():
            self.conn.executemany(
                """
                INSERT INTO trashed (id, thread_id, sender, subject, reason, trashed_at, purged)
                VALUES (?, ?, ?, ?, ?, ?, 0)
                ON CONFLICT(id) DO UPDATE SET
                    thread_id=excluded.thread_id,
                    sender=excluded.sender,
                    subject=excluded.subject,
                    reason=excluded.reason,
                    trashed_at=excluded.trashed_at,
                    purged=0,
                    purged_at=NULL
                """,
                [
                    (r.id, r.thread_id, r.sender, r.subject, r.reason,
                     r.trashed_at.astimezone(timezone.utc).isoformat())
                    for r in rows
                ],
            )
        return len(rows)

    def due_for_purge(self, grace_days: int) -> list[TrashedRow]:
        """Rows not yet purged whose trashed_at is older than the grace window."""
        cutoff = (_now() - timedelta(days=grace_days)).isoformat()
        cur = self.conn.execute(
            "SELECT id, thread_id, sender, subject, reason, trashed_at "
            "FROM trashed WHERE purged = 0 AND trashed_at <= ? ORDER BY trashed_at",
            (cutoff,),
        )
        return [
            TrashedRow(
                id=r["id"], thread_id=r["thread_id"], sender=r["sender"],
                subject=r["subject"], reason=r["reason"],
                trashed_at=datetime.fromisoformat(r["trashed_at"]),
            )
            for r in cur.fetchall()
        ]

    def mark_purged(self, ids: list[str]) -> int:
        if not ids:
            return 0
        with self._tx():
            self.conn.executemany(
                "UPDATE trashed SET purged = 1, purged_at = ? WHERE id = ?",
                [(_now().isoformat(), i) for i in ids],
            )
        return len(ids)

    def counts(self) -> dict[str, int]:
        cur = self.conn.execute(
            "SELECT "
            "  COUNT(*) AS total, "
            "  SUM(CASE WHEN purged = 0 THEN 1 ELSE 0 END) AS pending, "
            "  SUM(CASE WHEN purged = 1 THEN 1 ELSE 0 END) AS purged "
            "FROM trashed"
        )
        r = cur.fetchone()
        return {
            "total": r["total"] or 0,
            "pending": r["pending"] or 0,
            "purged": r["purged"] or 0,
        }
