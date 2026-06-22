"""Job execution strategies.

``ThreadRunner`` runs each job in a daemon thread (fine for a single instance; swap for a
queue/worker to scale out). ``InlineRunner`` runs synchronously — used by tests so a job is
finished by the time the enqueue endpoint returns.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable

logger = logging.getLogger(__name__)


class ThreadRunner:
    def submit(self, fn: Callable[[], None]) -> None:
        threading.Thread(target=self._guard(fn), daemon=True).start()

    @staticmethod
    def _guard(fn: Callable[[], None]) -> Callable[[], None]:
        def wrapped() -> None:
            try:
                fn()
            except Exception:  # pragma: no cover - defensive; fn handles its own errors
                logger.exception("Background job crashed")
        return wrapped


class InlineRunner:
    def submit(self, fn: Callable[[], None]) -> None:
        fn()
