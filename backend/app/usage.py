"""Tool usage logging.

Records who used the tool and how much they cleaned — account, action, emails affected,
approximate size, and how long execution took. This is a **local** log only: it writes a
structured line to stdout and appends to ``usage.jsonl`` under DATA_DIR for your own
aggregation. Nothing is transmitted off the machine.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from .engine.report import human_size

logger = logging.getLogger("gmail_cleanup.usage")

_USAGE_LOG = "usage.jsonl"


def record_usage(
    data_dir: str | Path,
    *,
    account: str,
    action: str,                 # "scan" | "cleanup"
    duration_seconds: float,
    emails: int = 0,
    approx_bytes: float = 0.0,
    extra: dict | None = None,
) -> dict:
    """Append one usage record to ``usage.jsonl`` and emit a structured log line."""
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "account": account,
        "action": action,
        "emails": int(emails),
        "approx_bytes": int(approx_bytes),
        "approx_size": human_size(approx_bytes),
        "duration_seconds": round(duration_seconds, 1),
    }
    if extra:
        rec.update(extra)

    try:
        d = Path(data_dir)
        d.mkdir(parents=True, exist_ok=True)
        with (d / _USAGE_LOG).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
    except OSError as e:  # never fail the request because logging failed
        logger.warning("Could not persist usage record: %s", e)

    logger.info(
        "USAGE action=%s account=%s emails=%d approx_size=%s duration=%.1fs",
        action, account, rec["emails"], rec["approx_size"], rec["duration_seconds"],
    )
    return rec
