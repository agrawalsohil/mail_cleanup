"""Sender-aggregation scan engine (story 3.2)."""

from app.engine.scan import scan_senders
from conftest import FakeGmailClient


def test_aggregates_and_normalizes_senders():
    fake = FakeGmailClient(messages={
        "1": "Acme News <News@Acme.com>",
        "2": "acme news <news@acme.com>",
        "3": "Bob <bob@x.io>",
        "4": "news@acme.com",
    })
    out = scan_senders(fake)
    # news@acme.com appears 3x (case-insensitive + bare address), bob@x.io once.
    assert [(s.address, s.count) for s in out] == [("news@acme.com", 3), ("bob@x.io", 1)]


def test_empty_mailbox_returns_empty():
    assert scan_senders(FakeGmailClient(messages={})) == []


def test_progress_reports_total():
    seen = []
    fake = FakeGmailClient(messages={"1": "a@b.com", "2": "c@d.com"})
    scan_senders(fake, progress=lambda done, total: seen.append((done, total)))
    assert seen[-1] == (2, 2)  # final tick is complete


def test_ties_broken_by_address():
    fake = FakeGmailClient(messages={"1": "z@z.com", "2": "a@a.com"})
    out = scan_senders(fake)
    assert [s.address for s in out] == ["a@a.com", "z@z.com"]  # equal counts -> alphabetical
