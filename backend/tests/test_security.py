"""Security hardening + privacy (Epic 11)."""

from conftest import FakeGmailClient


def test_security_headers_present(auth_client):
    client = auth_client(FakeGmailClient())
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "referrer-policy" in r.headers


def test_cross_origin_post_blocked(auth_client):
    client = auth_client(FakeGmailClient())
    r = client.post("/api/scan", headers={"origin": "https://evil.example"})
    assert r.status_code == 403


def test_same_origin_post_allowed(auth_client):
    client = auth_client(FakeGmailClient(messages={"1": "a@b.com"}))
    r = client.post("/api/scan", headers={"origin": "http://localhost:5173"})
    assert r.status_code == 200


def test_disconnect_wipes_data(auth_client, monkeypatch):
    # Avoid the real network revoke call.
    from app.auth import google_oauth

    monkeypatch.setattr(google_oauth, "revoke", lambda creds: None)

    client = auth_client(FakeGmailClient())
    # Seed a stored token + candidate list for the user.
    store = client.app_ref.state.token_store
    store.save("user@gmail.com", '{"refresh_token": "rt"}')
    client.post("/api/delete-list", data={"text": "a@x.com"})
    assert client.get("/api/delete-list").json()["count"] == 1

    r = client.post("/api/auth/disconnect")
    assert r.status_code == 200
    assert store.load("user@gmail.com") is None  # token wiped
