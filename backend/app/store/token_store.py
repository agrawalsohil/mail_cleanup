"""Per-user OAuth token store.

Tokens are encrypted at rest with Fernet (symmetric AES) and keyed by the user's Gmail
address. Storage is SQLite under ``DATA_DIR``; the same interface can be backed by another
store later. The encryption key comes from ``TOKEN_ENCRYPTION_KEY``; generate one with
``Fernet.generate_key()``.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tokens (
    email        TEXT PRIMARY KEY,
    token_blob   BLOB NOT NULL,   -- Fernet-encrypted Google credentials JSON
    updated_at   TEXT NOT NULL    -- ISO-8601 UTC
);
"""


class TokenStoreError(Exception):
    """Raised when the store is misconfigured (e.g. missing/invalid encryption key)."""


class TokenStore:
    """Encrypted, connection-per-instance token store; safe to build at app startup."""

    def __init__(self, db_path: str | Path, encryption_key: str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()
        self._fernet = self._build_fernet(encryption_key)

    @staticmethod
    def _build_fernet(key: str) -> Fernet:
        if not key:
            raise TokenStoreError(
                "TOKEN_ENCRYPTION_KEY is not set. Generate one with: "
                "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
            )
        try:
            return Fernet(key.encode() if isinstance(key, str) else key)
        except (ValueError, TypeError) as e:
            raise TokenStoreError(f"TOKEN_ENCRYPTION_KEY is not a valid Fernet key: {e}") from e

    @contextmanager
    def _tx(self):
        try:
            yield
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def save(self, email: str, token_json: str) -> None:
        """Encrypt and upsert the credentials JSON for *email*."""
        blob = self._fernet.encrypt(token_json.encode("utf-8"))
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._tx():
            self.conn.execute(
                """
                INSERT INTO tokens (email, token_blob, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET
                    token_blob=excluded.token_blob,
                    updated_at=excluded.updated_at
                """,
                (email.lower(), blob, stamp),
            )

    def load(self, email: str) -> str | None:
        """Return the decrypted credentials JSON for *email*, or None if absent."""
        cur = self.conn.execute(
            "SELECT token_blob FROM tokens WHERE email = ?", (email.lower(),)
        )
        row = cur.fetchone()
        if row is None:
            return None
        try:
            return self._fernet.decrypt(row["token_blob"]).decode("utf-8")
        except InvalidToken as e:
            raise TokenStoreError(
                f"Stored token for {email} could not be decrypted "
                "(wrong TOKEN_ENCRYPTION_KEY?)."
            ) from e

    def delete(self, email: str) -> None:
        with self._tx():
            self.conn.execute("DELETE FROM tokens WHERE email = ?", (email.lower(),))

    def close(self) -> None:
        self.conn.close()
