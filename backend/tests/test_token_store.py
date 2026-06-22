"""Encrypted token store (story 1.4)."""

import pytest
from cryptography.fernet import Fernet

from app.store.token_store import TokenStore, TokenStoreError


def _store(tmp_path):
    return TokenStore(tmp_path / "tokens.db", Fernet.generate_key().decode())


def test_save_load_round_trip(tmp_path):
    store = _store(tmp_path)
    store.save("User@Gmail.com", '{"refresh_token": "abc"}')
    # email is case-insensitive
    assert store.load("user@gmail.com") == '{"refresh_token": "abc"}'


def test_missing_token_returns_none(tmp_path):
    assert _store(tmp_path).load("nobody@gmail.com") is None


def test_tokens_are_encrypted_at_rest(tmp_path):
    store = _store(tmp_path)
    secret = '{"refresh_token": "super-secret-value"}'
    store.save("u@gmail.com", secret)
    raw = store.conn.execute("SELECT token_blob FROM tokens").fetchone()["token_blob"]
    assert b"super-secret-value" not in raw  # not stored in plaintext


def test_delete(tmp_path):
    store = _store(tmp_path)
    store.save("u@gmail.com", "{}")
    store.delete("u@gmail.com")
    assert store.load("u@gmail.com") is None


def test_missing_key_raises(tmp_path):
    with pytest.raises(TokenStoreError):
        TokenStore(tmp_path / "t.db", "")


def test_invalid_key_raises(tmp_path):
    with pytest.raises(TokenStoreError):
        TokenStore(tmp_path / "t.db", "not-a-valid-fernet-key")


def test_wrong_key_cannot_decrypt(tmp_path):
    s1 = _store(tmp_path)
    s1.save("u@gmail.com", "{}")
    s1.close()
    # Re-open same DB with a different key -> decryption fails loudly.
    s2 = TokenStore(tmp_path / "tokens.db", Fernet.generate_key().decode())
    with pytest.raises(TokenStoreError):
        s2.load("u@gmail.com")
