"""Background-job registry transitions (story 3.1)."""

from app.jobs.store import JobStore


def test_lifecycle_queued_running_done():
    store = JobStore()
    job = store.create("user@gmail.com", "scan")
    assert job.status == "queued" and job.progress == 0.0

    store.mark_running(job.id)
    assert store.get(job.id).status == "running"

    store.set_progress(job.id, 5, 10)
    assert store.get(job.id).progress == 50.0

    store.set_done(job.id, [{"address": "a@b.com", "count": 1}])
    j = store.get(job.id)
    assert j.status == "done"
    assert j.result == [{"address": "a@b.com", "count": 1}]


def test_error_path_records_message():
    store = JobStore()
    job = store.create("u@g.com", "scan")
    store.set_error(job.id, "boom")
    j = store.get(job.id)
    assert j.status == "error" and j.error == "boom"


def test_active_for_finds_only_in_flight_jobs():
    store = JobStore()
    j1 = store.create("u@g.com", "scan")
    assert store.active_for("u@g.com", "scan") is j1
    store.set_done(j1.id, [])
    assert store.active_for("u@g.com", "scan") is None
    # other users / types don't match
    store.create("u@g.com", "cleanup")
    assert store.active_for("other@g.com", "scan") is None


def test_unknown_job_returns_none():
    assert JobStore().get("nope") is None
