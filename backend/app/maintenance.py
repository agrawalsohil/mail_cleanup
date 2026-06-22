"""Artifact retention.

Generated artifacts (per-run PDFs, the executions log, per-user state DBs) live under
``DATA_DIR``. To keep storage bounded we purge files older than a TTL. Called best-effort
at startup; could also run on a timer/cron.

Note on durability: OAuth tokens are already persisted **encrypted** in SQLite via
``TokenStore``, and ledger/execution logs are written under ``DATA_DIR`` — both behind
small interfaces so they can move to another storage backend without touching the routes.
Job/candidate/preview state is intentionally in-memory and rebuilt per session.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

logger = logging.getLogger(__name__)

# Don't purge these — they are durable stores, not disposable artifacts.
_KEEP_NAMES = {"tokens.db"}


def purge_expired_artifacts(data_dir: str | Path, ttl_days: int) -> int:
    """Delete files under *data_dir* older than *ttl_days*. Returns the count removed.

    ``ttl_days <= 0`` disables purging. Durable stores (see ``_KEEP_NAMES``) are skipped.
    """
    if ttl_days <= 0:
        return 0
    root = Path(data_dir)
    if not root.exists():
        return 0
    cutoff = time.time() - ttl_days * 86400
    removed = 0
    for path in root.rglob("*"):
        if not path.is_file() or path.name in _KEEP_NAMES:
            continue
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                removed += 1
        except OSError as e:  # pragma: no cover - best effort
            logger.warning("Could not remove artifact %s: %s", path, e)
    return removed
