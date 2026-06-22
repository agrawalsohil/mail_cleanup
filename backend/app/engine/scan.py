"""Full-inbox sender aggregation (story 3.2).

Pages over the mailbox, fetches each message's ``From`` header (batched), normalizes to a
bare address, and counts messages per sender — the data the user downloads as Excel and
uses to choose who to delete. CLI-free and testable against a fake client.
"""

from __future__ import annotations

from dataclasses import dataclass

from .util import sender_address

# All mail the user can act on: excludes Trash and Spam so counts reflect the live mailbox.
DEFAULT_SCAN_QUERY = "-in:trash -in:spam"


@dataclass
class SenderCount:
    address: str
    count: int


def scan_senders(client, query: str = DEFAULT_SCAN_QUERY, progress=None) -> list[SenderCount]:
    """Return per-sender message counts for the mailbox, biggest first.

    *progress* (optional) is called as ``progress(done, total)`` as headers are fetched, so
    a job can report percent complete.
    """
    ids = client.search_ids(query)
    total = len(ids)
    if total == 0:
        return []

    def _tick(done: int) -> None:
        if progress:
            progress(done, total)

    senders = client.fetch_senders(ids, progress=_tick)

    counts: dict[str, int] = {}
    for _id, from_header in senders.items():
        addr = sender_address(from_header)
        if addr:
            counts[addr] = counts.get(addr, 0) + 1

    _tick(total)
    return sorted(
        (SenderCount(address=a, count=c) for a, c in counts.items()),
        key=lambda s: (-s.count, s.address),
    )
