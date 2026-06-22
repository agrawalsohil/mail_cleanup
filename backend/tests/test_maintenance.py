"""Artifact retention purge (story 9.3)."""

import os
import time

from app.maintenance import purge_expired_artifacts


def test_purges_old_files_keeps_recent_and_tokens(tmp_path):
    old = tmp_path / "reports" / "old.pdf"
    old.parent.mkdir(parents=True)
    old.write_text("x")
    recent = tmp_path / "recent.pdf"
    recent.write_text("y")
    tokens = tmp_path / "tokens.db"
    tokens.write_text("secret")

    # Age the old file beyond the TTL.
    old_time = time.time() - 40 * 86400
    os.utime(old, (old_time, old_time))
    os.utime(tokens, (old_time, old_time))  # even though old, tokens.db is kept

    removed = purge_expired_artifacts(tmp_path, ttl_days=30)
    assert removed == 1
    assert not old.exists()
    assert recent.exists()
    assert tokens.exists()  # durable store preserved


def test_ttl_zero_disables_purge(tmp_path):
    f = tmp_path / "a.pdf"
    f.write_text("x")
    os.utime(f, (0, 0))  # ancient
    assert purge_expired_artifacts(tmp_path, ttl_days=0) == 0
    assert f.exists()


def test_missing_dir_is_noop(tmp_path):
    assert purge_expired_artifacts(tmp_path / "nope", ttl_days=30) == 0
