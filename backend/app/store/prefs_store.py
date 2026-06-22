"""Per-user remembered delete-senders (enhancement: auto-select on next scan).

Every sender a user submits for deletion is remembered here so the next scan's Excel can
pre-tick the ``Delete?`` column for them. Persisted in SQLite under DATA_DIR so it survives
restarts; keyed by the user's email (user-level, never shared across accounts).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS delete_prefs (
    email     TEXT NOT NULL,
    address   TEXT NOT NULL,
    PRIMARY KEY (email, address)
);
"""


class PrefsStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def add(self, email: str, addresses: list[str]) -> None:
        """Remember *addresses* as delete-choices for *email* (union; idempotent)."""
        rows = [(email.lower(), a.strip().lower()) for a in addresses if a.strip()]
        if not rows:
            return
        self.conn.executemany(
            "INSERT OR IGNORE INTO delete_prefs (email, address) VALUES (?, ?)", rows
        )
        self.conn.commit()

    def get(self, email: str) -> set[str]:
        """Return the set of remembered delete-addresses for *email*."""
        cur = self.conn.execute(
            "SELECT address FROM delete_prefs WHERE email = ?", (email.lower(),)
        )
        return {r[0] for r in cur.fetchall()}

    def remove(self, email: str, addresses: list[str]) -> None:
        rows = [(email.lower(), a.strip().lower()) for a in addresses if a.strip()]
        if rows:
            self.conn.executemany(
                "DELETE FROM delete_prefs WHERE email = ? AND address = ?", rows
            )
            self.conn.commit()

    def clear(self, email: str) -> None:
        self.conn.execute("DELETE FROM delete_prefs WHERE email = ?", (email.lower(),))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
