"""Shared test fixtures and helpers."""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.engine.config import CleanupConfig
from app.engine.gmail_client import MessageMeta


def make_meta(
    sender="Acme News <news@acme.com>",
    subject="Big Sale today",
    label_ids=None,
    has_list_unsubscribe=False,
    mid="m1",
):
    return MessageMeta(
        id=mid,
        thread_id="t1",
        sender=sender,
        subject=subject,
        label_ids=label_ids or ["CATEGORY_PROMOTIONS"],
        has_list_unsubscribe=has_list_unsubscribe,
    )


def make_cleanup(**over):
    base = dict(
        delete_senders=[],
        verify_list_unsubscribe_per_sender=True,
        size_sample_per_sender=3,
        delete_older_than_days=0,
    )
    base.update(over)
    return CleanupConfig(**base)


class FakeGmailClient:
    """In-memory stand-in for the engine GmailClient used across API tests.

    Configure ``profile_email`` to drive the account guard, ``sender_ids`` (addr -> [ids])
    and ``id_meta`` (id -> (has_unsub, size)) for scan/cleanup, and ``messages`` (raw From
    headers per id) for the sender-aggregation scan.
    """

    def __init__(self, profile_email="user@gmail.com", sender_ids=None, id_meta=None,
                 messages=None, dry_run=True):
        self.profile_email = profile_email
        self.sender_ids = sender_ids or {}
        self.id_meta = id_meta or {}
        self.messages = messages or {}     # id -> From header (for scan aggregation)
        self.dry_run = dry_run
        self.trashed: list[str] = []
        self.queries: list[str] = []

    def get_profile(self):
        return {"emailAddress": self.profile_email, "messagesTotal": 1234, "threadsTotal": 567}

    def search_ids(self, q, max_results=0):
        self.queries.append(q)
        if q.startswith("from:"):
            addr = q.split("from:", 1)[1].split(" ")[0]
            return list(self.sender_ids.get(addr, []))
        # Non-sender query (full scan): return every known message id.
        return list(self.messages.keys())

    def sample_batch(self, ids, chunk=50, progress=None):
        return {i: self.id_meta[i] for i in ids if i in self.id_meta}

    def fetch_senders(self, ids, chunk=100, progress=None):
        out = {i: self.messages[i] for i in ids if i in self.messages}
        if progress:
            progress(len(out))
        return out

    def trash(self, ids):
        if not self.dry_run:
            self.trashed.extend(ids)
        return len(ids)


@pytest.fixture
def test_settings(tmp_path):
    from app.settings import Settings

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
def auth_client(test_settings):
    """Factory: a TestClient with a signed-in user and a fake GmailClient injected.

    Bypasses the OAuth session (covered by test_auth_flow) by overriding require_email and
    authorized_client, so route logic + the account guard can be tested directly.
    """
    from app.auth.deps import authorized_client, require_email
    from app.main import create_app

    from app.jobs.runner import InlineRunner

    def _make(fake: FakeGmailClient, email="user@gmail.com"):
        app = create_app(settings=test_settings)
        app.dependency_overrides[require_email] = lambda: email
        app.dependency_overrides[authorized_client] = lambda: fake
        app.state.runner = InlineRunner()  # jobs finish synchronously in tests
        client = TestClient(app)
        client.app_ref = app  # expose for overrides/state in tests
        return client

    return _make
