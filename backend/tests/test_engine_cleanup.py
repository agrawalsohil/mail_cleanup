"""Port of the reference cleanup tests, run against the vendored engine.

Confirms the safe-to-delete behaviour survived the copy: verify-unsubscribe gating,
age filter, state recording, dry-run no-op, and dedup across senders.
"""

from types import SimpleNamespace

from app.engine.cleanup import run_cleanup
from conftest import make_cleanup


class FakeClient:
    def __init__(self, sender_ids, id_meta, dry_run=False):
        self.sender_ids = sender_ids        # addr -> [ids]
        self.id_meta = id_meta              # id -> (has_unsub, size_bytes)
        self.trashed = []
        self.dry_run = dry_run
        self.queries = []

    def search_ids(self, q):
        self.queries.append(q)
        addr = q.split("from:", 1)[1].split(" ")[0]
        return list(self.sender_ids.get(addr, []))

    def sample_batch(self, ids):
        return {i: self.id_meta[i] for i in ids if i in self.id_meta}

    def trash(self, ids):
        if not self.dry_run:
            self.trashed.extend(ids)
        return len(ids)


class FakeState:
    def __init__(self):
        self.rows = []

    def record_trashed(self, rows):
        self.rows.extend(rows)
        return len(rows)


def cfg_with(**over):
    return SimpleNamespace(cleanup=make_cleanup(**over))


def test_trashes_bulk_sender_and_estimates_size():
    client = FakeClient(
        sender_ids={"a@x.com": ["1", "2", "3", "4"]},
        id_meta={"1": (True, 1000), "2": (True, 2000), "3": (True, 3000), "4": (True, 0)},
    )
    res = run_cleanup(client, cfg_with(delete_senders=["a@x.com"], size_sample_per_sender=3))
    assert res.trashed == 4
    assert client.trashed == ["1", "2", "3", "4"]
    assert res.est_bytes == 2000 * 4


def test_skips_sender_without_unsubscribe_when_verify_on():
    client = FakeClient(sender_ids={"keep@y.com": ["9"]}, id_meta={"9": (False, 500)})
    res = run_cleanup(client, cfg_with(delete_senders=["keep@y.com"],
                                       verify_list_unsubscribe_per_sender=True))
    assert res.trashed == 0 and client.trashed == []
    assert [s.address for s in res.skipped_no_unsub] == ["keep@y.com"]


def test_verify_off_trashes_regardless_of_header():
    client = FakeClient(sender_ids={"keep@y.com": ["9"]}, id_meta={"9": (False, 500)})
    res = run_cleanup(client, cfg_with(delete_senders=["keep@y.com"],
                                       verify_list_unsubscribe_per_sender=False))
    assert res.trashed == 1 and client.trashed == ["9"]


def test_age_filter_added_to_query():
    client = FakeClient(sender_ids={"a@x.com": ["1"]}, id_meta={"1": (True, 10)})
    run_cleanup(client, cfg_with(delete_senders=["a@x.com"], delete_older_than_days=90))
    assert any("older_than:90d" in q for q in client.queries)


def test_no_age_filter_when_zero():
    client = FakeClient(sender_ids={"a@x.com": ["1"]}, id_meta={"1": (True, 10)})
    run_cleanup(client, cfg_with(delete_senders=["a@x.com"], delete_older_than_days=0))
    assert all("older_than" not in q for q in client.queries)


def test_records_to_state_when_applied():
    client = FakeClient(sender_ids={"a@x.com": ["1", "2"]},
                        id_meta={"1": (True, 10), "2": (True, 10)})
    state = FakeState()
    run_cleanup(client, cfg_with(delete_senders=["a@x.com"]), state=state)
    assert {r.id for r in state.rows} == {"1", "2"}
    assert all(r.sender == "a@x.com" and r.reason == "delete_senders" for r in state.rows)


def test_dry_run_does_not_trash_or_record():
    client = FakeClient(sender_ids={"a@x.com": ["1", "2"]},
                        id_meta={"1": (True, 10), "2": (True, 10)}, dry_run=True)
    state = FakeState()
    res = run_cleanup(client, cfg_with(delete_senders=["a@x.com"]), state=state)
    assert res.trashed == 2
    assert client.trashed == []
    assert state.rows == []


def test_overlapping_ids_across_senders_are_deduped():
    client = FakeClient(
        sender_ids={"a@x.com": ["1", "2"], "b@y.com": ["2", "3"]},
        id_meta={"1": (True, 10), "2": (True, 10), "3": (True, 10)},
    )
    res = run_cleanup(client, cfg_with(delete_senders=["a@x.com", "b@y.com"]))
    assert res.trashed == 3
    assert sorted(client.trashed) == ["1", "2", "3"]


def test_empty_delete_list_is_noop():
    client = FakeClient(sender_ids={}, id_meta={})
    res = run_cleanup(client, cfg_with(delete_senders=[]))
    assert res.trashed == 0 and res.senders_total == 0
