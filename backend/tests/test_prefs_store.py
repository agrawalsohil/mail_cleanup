"""Per-user remembered delete-senders store."""

from app.store.prefs_store import PrefsStore


def test_add_get_roundtrip_case_insensitive(tmp_path):
    s = PrefsStore(tmp_path / "prefs.db")
    s.add("User@X.com", ["A@b.com", "c@d.com"])
    assert s.get("user@x.com") == {"a@b.com", "c@d.com"}


def test_union_and_idempotent(tmp_path):
    s = PrefsStore(tmp_path / "prefs.db")
    s.add("u@x.com", ["a@b.com"])
    s.add("u@x.com", ["a@b.com", "e@f.com"])  # re-add + new
    assert s.get("u@x.com") == {"a@b.com", "e@f.com"}


def test_persists_across_instances(tmp_path):
    PrefsStore(tmp_path / "prefs.db").add("u@x.com", ["a@b.com"])
    assert PrefsStore(tmp_path / "prefs.db").get("u@x.com") == {"a@b.com"}


def test_user_scoped(tmp_path):
    s = PrefsStore(tmp_path / "prefs.db")
    s.add("a@x.com", ["x@y.com"])
    assert s.get("b@x.com") == set()  # other user sees nothing


def test_remove_and_clear(tmp_path):
    s = PrefsStore(tmp_path / "prefs.db")
    s.add("u@x.com", ["a@b.com", "c@d.com"])
    s.remove("u@x.com", ["a@b.com"])
    assert s.get("u@x.com") == {"c@d.com"}
    s.clear("u@x.com")
    assert s.get("u@x.com") == set()
