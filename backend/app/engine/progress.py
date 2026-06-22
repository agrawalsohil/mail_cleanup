"""Time-based progress reporting with ETA.

Prints at most once per interval (default 2 min) so long sender-by-sender runs
report '% complete + approximate time left' without flooding the log. Output is
flushed explicitly because stdout is block-buffered when writing to a file.
"""

from __future__ import annotations

import sys
import time
from typing import Callable


def format_duration(seconds: float) -> str:
    """'1h 03m', '4m 05s', '12s' — compact human duration."""
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


def eta_seconds(done: int, total: int, elapsed: float) -> float | None:
    """Estimate seconds remaining from a linear rate. None if not yet estimable."""
    if done <= 0 or total <= 0 or done >= total:
        return 0.0 if done >= total and total > 0 else None
    rate = elapsed / done
    return rate * (total - done)


def progress_line(done: int, total: int, elapsed: float, unit: str = "") -> str:
    pct = (100.0 * done / total) if total else 0.0
    eta = eta_seconds(done, total, elapsed)
    eta_str = "?" if eta is None else f"~{format_duration(eta)}"
    suffix = f" {unit}" if unit else ""
    return (f"[progress] {pct:5.1f}%  ({done}/{total}{suffix})  "
            f"elapsed {format_duration(elapsed)}  ETA {eta_str}")


class ProgressReporter:
    """Call .tick(done) each iteration; it emits a line every *interval* seconds."""

    def __init__(self, total: int, interval: float = 120.0, unit: str = "senders",
                 emit: Callable[[str], None] | None = None):
        self.total = total
        self.interval = interval
        self.unit = unit
        self._emit = emit or self._default_emit
        self._start = time.monotonic()
        self._last = 0.0  # force first tick to print

    @staticmethod
    def _default_emit(line: str) -> None:
        print(line)
        sys.stdout.flush()

    def tick(self, done: int, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (now - self._last) < self.interval and done < self.total:
            return
        self._last = now
        self._emit(progress_line(done, self.total, now - self._start, self.unit))

    def done(self) -> None:
        self.tick(self.total, force=True)
