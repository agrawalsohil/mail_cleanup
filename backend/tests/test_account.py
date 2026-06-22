"""Account confirmation + live-email guard (Epic 2)."""

from conftest import FakeGmailClient


def test_account_returns_profile(auth_client):
    client = auth_client(FakeGmailClient(profile_email="user@gmail.com"))
    r = client.get("/api/account")
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == "user@gmail.com"
    assert body["messages_total"] == 1234
    assert body["threads_total"] == 567


def test_account_requires_auth(auth_client, test_settings):
    # Build an app WITHOUT the auth override -> no session -> 401.
    from app.main import create_app
    from fastapi.testclient import TestClient

    c = TestClient(create_app(settings=test_settings))
    assert c.get("/api/account").status_code == 401


def test_guard_rejects_mismatched_live_account(auth_client):
    # Session says user@gmail.com but the live Gmail profile is someone else -> 409.
    client = auth_client(FakeGmailClient(profile_email="other@gmail.com"), email="user@gmail.com")
    r = client.get("/api/account")
    assert r.status_code == 409
