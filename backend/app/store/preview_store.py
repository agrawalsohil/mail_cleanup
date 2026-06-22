"""Per-user record of the last cleanup dry-run preview (safety rail, story 6.5).

Apply is only allowed if the user has previewed the *exact* sender set they're about to
delete in this session. We store the sender set the preview was computed for so apply can
detect a stale preview (the list changed since) and force a re-preview.
"""

from __future__ import annotations

import threading
from typing import Any


class PreviewStore:
    def __init__(self) -> None:
        self._by_user: dict[str, tuple[frozenset[str], bool, Any]] = {}
        self._lock = threading.Lock()

    def set(self, email: str, senders: list[str], verify: bool, result: Any) -> None:
        with self._lock:
            self._by_user[email.lower()] = (frozenset(senders), verify, result)

    def matches(self, email: str, senders: list[str], verify: bool) -> bool:
        """True if a preview exists for *email* computed for exactly these senders+verify."""
        with self._lock:
            entry = self._by_user.get(email.lower())
            return entry is not None and entry[0] == frozenset(senders) and entry[1] == verify

    def clear(self, email: str) -> None:
        with self._lock:
            self._by_user.pop(email.lower(), None)
