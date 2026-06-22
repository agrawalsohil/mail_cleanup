"""Settings -> engine Config mapping (story 0.3)."""

import pytest

from app.settings import Settings


def _settings(**over):
    base = dict(
        google_client_id="cid",
        google_client_secret="secret",
        session_secret="x" * 40,
        delete_older_than_days=30,
        verify_list_unsubscribe=True,
        size_sample_per_sender=3,
        purge_grace_days=14,
    )
    base.update(over)
    return Settings(**base)


def test_env_maps_into_engine_config():
    cfg = _settings().to_engine_config(delete_senders=["A@X.com", "b@y.com"])
    assert cfg.cleanup.delete_older_than_days == 30
    assert cfg.cleanup.verify_list_unsubscribe_per_sender is True
    assert cfg.cleanup.size_sample_per_sender == 3
    assert cfg.purge.grace_days == 14
    # senders normalized: lower-cased, de-duped, sorted
    assert cfg.cleanup.delete_senders == ["a@x.com", "b@y.com"]


def test_delete_senders_default_empty_for_scan_flow():
    cfg = _settings().to_engine_config()
    assert cfg.cleanup.delete_senders == []


def test_invalid_sample_size_rejected():
    with pytest.raises(ValueError):
        _settings(size_sample_per_sender=0).to_engine_config()


def test_negative_age_rejected():
    with pytest.raises(ValueError):
        _settings(delete_older_than_days=-1).to_engine_config()
