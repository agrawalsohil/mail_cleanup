"""Cleanup preview + apply (Epic 6), including the safety rails (story 6.5)."""

from conftest import FakeGmailClient

SENDER_IDS = {"a@x.com": ["1", "2"], "b@y.com": ["3"]}
ID_META = {"1": (True, 100), "2": (True, 100), "3": (True, 100)}


def _read_fake():
    return FakeGmailClient(sender_ids=SENDER_IDS, id_meta=ID_META, dry_run=True)


def _submit(client, senders="a@x.com b@y.com"):
    client.post("/api/delete-list", data={"text": senders})


def test_preview_counts_and_writes_nothing(auth_client):
    read = _read_fake()
    client = auth_client(read)
    _submit(client)
    r = client.post("/api/cleanup/preview")
    assert r.status_code == 200
    body = r.json()
    assert body["would_trash"] == 3
    assert body["older_than_days"] == 30
    assert read.trashed == []  # dry-run: nothing trashed


def test_preview_requires_candidates(auth_client):
    client = auth_client(_read_fake())
    assert client.post("/api/cleanup/preview").status_code == 400


def test_apply_requires_confirm(auth_client):
    client = auth_client(_read_fake())
    _submit(client)
    client.post("/api/cleanup/preview")
    assert client.post("/api/cleanup/apply", json={"confirm": False}).status_code == 400


def test_apply_requires_fresh_preview(auth_client):
    client = auth_client(_read_fake())
    _submit(client)
    # No preview yet -> 412.
    assert client.post("/api/cleanup/apply", json={"confirm": True}).status_code == 412


def test_apply_rejects_stale_preview(auth_client):
    client = auth_client(_read_fake())
    _submit(client, "a@x.com b@y.com")
    client.post("/api/cleanup/preview")
    # Change the list after previewing -> preview is stale -> 412.
    _submit(client, "a@x.com")
    assert client.post("/api/cleanup/apply", json={"confirm": True}).status_code == 412


def test_apply_moves_mail_to_trash(auth_client):
    client = auth_client(_read_fake())
    write = FakeGmailClient(sender_ids=SENDER_IDS, id_meta=ID_META, dry_run=False)
    client.app_ref.state.write_client_factory = lambda email: write

    _submit(client)
    client.post("/api/cleanup/preview")
    r = client.post("/api/cleanup/apply", json={"confirm": True})
    assert r.status_code == 200
    job_id = r.json()["job_id"]

    status = client.get(f"/api/cleanup/{job_id}").json()
    assert status["status"] == "done"
    assert status["result"]["would_trash"] == 3
    assert sorted(write.trashed) == ["1", "2", "3"]  # real trash happened


def test_cleanup_status_unknown_404(auth_client):
    client = auth_client(_read_fake())
    assert client.get("/api/cleanup/nope").status_code == 404


def test_skip_bulk_check_trashes_non_bulk_sender(auth_client):
    # A sender with NO List-Unsubscribe/bulk header: skipped by default, deleted when the
    # user opts to skip the bulk check (enhancement #2).
    non_bulk = {"x@y.com": ["1"]}
    meta = {"1": (False, 50)}  # has_unsub=False -> not detected as bulk
    client = auth_client(FakeGmailClient(sender_ids=non_bulk, id_meta=meta, dry_run=True))
    write = FakeGmailClient(sender_ids=non_bulk, id_meta=meta, dry_run=False)
    client.app_ref.state.write_client_factory = lambda email: write
    client.post("/api/delete-list", data={"text": "x@y.com"})

    # Default (verify) -> skipped.
    assert client.post("/api/cleanup/preview", json={"verify": None}).json()["would_trash"] == 0
    # Skip the bulk check -> it would be trashed.
    assert client.post("/api/cleanup/preview", json={"verify": False}).json()["would_trash"] == 1

    # Apply must use the SAME verify the preview was run with.
    assert client.post("/api/cleanup/apply",
                       json={"confirm": True, "verify": True}).status_code == 412
    r = client.post("/api/cleanup/apply", json={"confirm": True, "verify": False})
    assert r.status_code == 200
    assert write.trashed == ["1"]


def test_usage_log_written_on_apply(auth_client, test_settings):
    client = auth_client(_read_fake())
    write = FakeGmailClient(sender_ids=SENDER_IDS, id_meta=ID_META, dry_run=False)
    client.app_ref.state.write_client_factory = lambda email: write
    _submit(client)
    client.post("/api/cleanup/preview")
    client.post("/api/cleanup/apply", json={"confirm": True})

    usage_file = test_settings.data_dir / "usage.jsonl"
    assert usage_file.exists()
    content = usage_file.read_text(encoding="utf-8")
    assert '"action": "cleanup"' in content
    assert '"emails": 3' in content
    assert '"duration_seconds"' in content
