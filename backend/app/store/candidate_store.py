"""Per-user store for the submitted delete-sender candidate list (Epic 5).

Holds the validated addresses a user wants to delete, between submission (Epic 5),
preview, and apply (Epic 6). In-memory for now; the same interface can be backed durably
in Epic 9. Keyed by the user's email.
"""

from __future__ import annotations

import threading


class CandidateStore:
    def __init__(self) -> None:
        self._by_user: dict[str, list[str]] = {}
        self._lock = threading.Lock()

    def set(self, email: str, addresses: list[str]) -> None:
        with self._lock:
            self._by_user[email.lower()] = list(addresses)

    def get(self, email: str) -> list[str] | None:
        with self._lock:
            v = self._by_user.get(email.lower())
            return list(v) if v is not None else None

    def clear(self, email: str) -> None:
        with self._lock:
            self._by_user.pop(email.lower(), None)
