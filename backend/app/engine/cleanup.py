"""v3 cleanup: move all (old) mail from a safe-to-delete sender list to Trash.

For each address in cfg.cleanup.delete_senders we:
  1. search `from:<addr> older_than:<N>d` for its message ids (excludes Trash/Spam),
  2. sample a few of its messages — batched across all senders in one fast pass — to
     confirm it is bulk (List-Unsubscribe) and estimate average size,
  3. move all of that sender's matching mail to Trash (recoverable) and record it in the
     state DB, so `purge` can permanently delete it after the grace period.

Deletion is recoverable (Trash), age-gated, and tracked — replacing the v2 direct-delete.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .config import Config
from .gmail_client import GmailClient
from .progress import ProgressReporter
from .state import TrashedRow

logger = logging.getLogger(__name__)


@dataclass
class SenderResult:
    address: str
    count: int
    est_bytes: float
    has_unsub: bool


@dataclass
class CleanupResult:
    senders_total: int          # addresses on the delete-list
    senders_with_mail: int      # addresses that had any matching (old enough) mail
    trashed: int                # messages moved to Trash (would-be count in dry-run)
    est_bytes: float            # estimated total size of trashed mail
    older_than_days: int
    per_sender: list[SenderResult] = field(default_factory=list)
    skipped_no_unsub: list[SenderResult] = field(default_factory=list)


def _sender_ids_with_retry(client: GmailClient, query: str):
    from googleapiclient.errors import HttpError

    for attempt in (1, 2, 3):
        try:
            return client.search_ids(query)
        except HttpError as e:
            if getattr(e.resp, "status", None) == 429 and attempt < 3:
                time.sleep(2 * attempt)
                continue
            raise
    return []


def run_cleanup(client: GmailClient, cfg: Config, state=None) -> CleanupResult:
    """Trash all (old enough) mail from each safe-to-delete sender."""
    senders = cfg.cleanup.delete_senders
    verify = cfg.cleanup.verify_list_unsubscribe_per_sender
    sample_n = cfg.cleanup.size_sample_per_sender
    older = cfg.cleanup.delete_older_than_days
    age_q = f" older_than:{older}d" if older else ""

    if not senders:
        logger.warning("delete_senders is empty; nothing to do")
        return CleanupResult(0, 0, 0, 0.0, older)

    logger.info("Cleanup over %d senders (older_than=%s, verify_unsub=%s)",
                len(senders), f"{older}d" if older else "none", verify)

    # Phase 1: find each sender's matching message ids (the long, per-sender loop).
    reporter = ProgressReporter(len(senders), interval=120, unit="senders")
    sender_ids: dict[str, list[str]] = {}
    sample_targets: list[str] = []
    for i, addr in enumerate(senders):
        ids = _sender_ids_with_retry(client, f"from:{addr}{age_q}")
        if ids:
            sender_ids[addr] = ids
            sample_targets.extend(ids[:sample_n])
        reporter.tick(i + 1)
    reporter.done()

    # Phase 2: sample unsubscribe + size for all senders in one batched pass.
    logger.info("Sampling %d messages across %d senders", len(sample_targets), len(sender_ids))
    samples = client.sample_batch(sample_targets) if sample_targets else {}

    # Phase 3: decide per sender.
    per_sender: list[SenderResult] = []
    skipped: list[SenderResult] = []
    all_ids: list[str] = []
    total_bytes = 0.0
    for addr, ids in sender_ids.items():
        s = [samples[m] for m in ids[:sample_n] if m in samples]
        has_unsub = any(u for u, _ in s)
        sizes = [sz for _, sz in s]
        avg = (sum(sizes) / len(sizes)) if sizes else 0.0
        sr = SenderResult(addr, len(ids), avg * len(ids), has_unsub)
        if verify and not has_unsub:
            skipped.append(sr)
        else:
            per_sender.append(sr)
            all_ids.extend(ids)
            total_bytes += sr.est_bytes

    # Phase 4: move to Trash (recoverable) + record in state DB for later purge.
    # Dedupe: Gmail `from:` can match one message under two listed senders.
    all_ids = list(dict.fromkeys(all_ids))
    trashed = client.trash(all_ids) if all_ids else 0
    if all_ids and not client.dry_run and state is not None:
        now = datetime.now(timezone.utc)
        addr_by_id = {mid: s.address for s in per_sender for mid in sender_ids[s.address]}
        state.record_trashed([
            TrashedRow(id=mid, thread_id="", sender=addr_by_id.get(mid, ""),
                       subject="", reason="delete_senders", trashed_at=now)
            for mid in all_ids
        ])

    return CleanupResult(
        senders_total=len(senders),
        senders_with_mail=len(per_sender) + len(skipped),
        trashed=trashed,
        est_bytes=total_bytes,
        older_than_days=older,
        per_sender=sorted(per_sender, key=lambda s: -s.count),
        skipped_no_unsub=sorted(skipped, key=lambda s: -s.count),
    )
