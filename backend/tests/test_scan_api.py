"""Scan endpoints (stories 3.3/3.4) — run with the InlineRunner so jobs finish at enqueue."""

from conftest import FakeGmailClient


def _fake():
    return FakeGmailClient(messages={
        "1": "News <news@acme.com>",
        "2": "news@acme.com",
        "3": "Bob <bob@x.io>",
    })


def test_scan_runs_and_returns_result(auth_client):
    client = auth_client(_fake())
    r = client.post("/api/scan")
    assert r.status_code == 200
    job_id = r.json()["job_id"]

    status = client.get(f"/api/scan/{job_id}").json()
    assert status["status"] == "done"
    assert status["progress"] == 100.0

    result = client.get(f"/api/scan/{job_id}/result").json()
    assert result["total"] == 2
    assert result["senders"][0] == {"address": "news@acme.com", "count": 2}
    assert result["preselected_count"] == 0  # nothing remembered yet for this user


class _NoopRunner:
    """Never executes the task, so the job stays queued/running for these tests."""

    def submit(self, fn):
        pass


def test_concurrent_scan_rejected(auth_client):
    client = auth_client(_fake())
    client.app_ref.state.runner = _NoopRunner()
    assert client.post("/api/scan").status_code == 200
    assert client.post("/api/scan").status_code == 409  # one already in flight


def test_result_before_done_is_409(auth_client):
    client = auth_client(_fake())
    client.app_ref.state.runner = _NoopRunner()
    job_id = client.post("/api/scan").json()["job_id"]
    assert client.get(f"/api/scan/{job_id}/result").status_code == 409


def test_unknown_job_404(auth_client):
    client = auth_client(_fake())
    assert client.get("/api/scan/doesnotexist").status_code == 404
    assert client.get("/api/scan/doesnotexist/result").status_code == 404


def test_other_users_job_not_visible(auth_client):
    # A job created by user A is not visible to user B (ownership/isolation -> 404).
    fake_a = FakeGmailClient(profile_email="a@gmail.com", messages={"1": "x@y.com"})
    client_a = auth_client(fake_a, email="a@gmail.com")
    job_id = client_a.post("/api/scan").json()["job_id"]

    fake_b = FakeGmailClient(profile_email="b@gmail.com", messages={"1": "x@y.com"})
    client_b = auth_client(fake_b, email="b@gmail.com")
    assert client_b.get(f"/api/scan/{job_id}").status_code == 404
