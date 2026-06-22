"""Credential refresh logic (story 1.4) — exercised with a fake creds object."""

import pytest

from app.auth.google_oauth import AuthError, refresh_if_needed


class FakeCreds:
    def __init__(self, valid, expired=False, refresh_token=None):
        self.valid = valid
        self.expired = expired
        self.refresh_token = refresh_token
        self.refreshed = False

    def refresh(self, _request):
        self.refreshed = True
        self.valid = True
        self.expired = False


def test_valid_creds_not_refreshed():
    creds = FakeCreds(valid=True)
    assert refresh_if_needed(creds) is False
    assert creds.refreshed is False


def test_expired_with_refresh_token_is_refreshed():
    creds = FakeCreds(valid=False, expired=True, refresh_token="rt")
    assert refresh_if_needed(creds) is True
    assert creds.refreshed is True
    assert creds.valid is True


def test_invalid_without_refresh_token_raises():
    creds = FakeCreds(valid=False, expired=True, refresh_token=None)
    with pytest.raises(AuthError):
        refresh_if_needed(creds)
