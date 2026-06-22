"""OAuth login flow, callback, session, and current-user (stories 1.1-1.3).

Google's network calls (``fetch_credentials``, ``fetch_email``) are monkeypatched, and the
CSRF state generator is pinned, so the full flow runs offline.
"""

from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.api import auth as auth_api
from app.auth import google_oauth
from app.main import create_app
from app.settings import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(
        google_client_id="test-client-id.apps.googleusercontent.com",
        google_client_secret="test-secret",
        oauth_redirect_uri="http://localhost:8000/api/auth/callback",
        session_secret="s" * 48,
        token_encryption_key=Fernet.generate_key().decode(),
        data_dir=tmp_path,
        frontend_origin="http://localhost:5173",
    )


@pytest.fixture
def client(settings):
    app = create_app(settings=settings)
    return TestClient(app, follow_redirects=False)


class FakeCreds:
    def to_json(self):
        return '{"refresh_token": "rt", "token": "at"}'


def test_login_redirects_to_google(client):
    r = client.get("/api/auth/login")
    assert r.status_code == 302
    loc = r.headers["location"]
    parsed = urlparse(loc)
    assert parsed.netloc == "accounts.google.com"
    q = parse_qs(parsed.query)
    assert q["client_id"] == ["test-client-id.apps.googleusercontent.com"]
    assert q["redirect_uri"] == ["http://localhost:8000/api/auth/callback"]
    assert "https://mail.google.com/" in q["scope"][0]
    assert q["state"][0]  # CSRF state present


def test_callback_rejects_missing_state(client):
    # No prior /login -> session has no oauth_state.
    r = client.get("/api/auth/callback?state=whatever&code=abc")
    assert r.status_code == 400


def test_callback_rejects_mismatched_state(client, monkeypatch):
    monkeypatch.setattr(auth_api.secrets, "token_urlsafe", lambda n: "fixedstate")
    client.get("/api/auth/login")  # sets session oauth_state=fixedstate
    r = client.get("/api/auth/callback?state=WRONG&code=abc")
    assert r.status_code == 400


def test_full_login_callback_me_logout(client, monkeypatch):
    monkeypatch.setattr(auth_api.secrets, "token_urlsafe", lambda n: "fixedstate")
    monkeypatch.setattr(
        google_oauth, "fetch_credentials", lambda s, st, url, code_verifier=None: FakeCreds()
    )
    monkeypatch.setattr(google_oauth, "fetch_email", lambda creds: "user@gmail.com")

    # Not authenticated yet.
    assert client.get("/api/me").status_code == 401

    client.get("/api/auth/login")
    r = client.get("/api/auth/callback?state=fixedstate&code=abc")
    assert r.status_code == 302
    assert r.headers["location"] == "http://localhost:5173"

    # Token was persisted (encrypted) for the user.
    assert client.app.state.token_store.load("user@gmail.com") is not None

    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.json() == {"email": "user@gmail.com", "connected": True}

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/me").status_code == 401


def test_login_500_when_client_not_configured(tmp_path):
    settings = Settings(
        google_client_id="",
        session_secret="s" * 48,
        token_encryption_key=Fernet.generate_key().decode(),
        data_dir=tmp_path,
    )
    c = TestClient(create_app(settings=settings), follow_redirects=False)
    assert c.get("/api/auth/login").status_code == 500
