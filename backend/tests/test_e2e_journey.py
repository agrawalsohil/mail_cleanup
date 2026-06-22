"""End-to-end happy path against a mocked Gmail layer (story 12.1).

Walks the full product journey on one client:
account -> scan -> download Excel -> submit delete-list -> preview -> apply -> reports.
"""

from io import BytesIO

from openpyxl import load_workbook

from conftest import FakeGmailClient

# Mailbox: 5 messages from 3 senders; all bulk (List-Unsubscribe) so none are skipped.
MESSAGES = {
    "1": "Acme <news@acme.com>",
    "2": "news@acme.com",
    "3": "Shop <deals@shop.com>",
    "4": "deals@shop.com",
    "5": "Real Person <friend@home.com>",
}
SENDER_IDS = {"news@acme.com": ["1", "2"], "deals@shop.com": ["3", "4"]}
ID_META = {m: (True, 1000) for m in ["1", "2", "3", "4"]}


def test_full_journey(auth_client):
    read = FakeGmailClient(profile_email="user@gmail.com", messages=MESSAGES,
                           sender_ids=SENDER_IDS, id_meta=ID_META, dry_run=True)
    client = auth_client(read)
    write = FakeGmailClient(messages=MESSAGES, sender_ids=SENDER_IDS, id_meta=ID_META,
                            dry_run=False)
    client.app_ref.state.write_client_factory = lambda email: write

    # 1. Confirm account.
    acct = client.get("/api/account")
    assert acct.status_code == 200 and acct.json()["email"] == "user@gmail.com"

    # 2. Scan the inbox.
    scan_job = client.post("/api/scan").json()["job_id"]
    assert client.get(f"/api/scan/{scan_job}").json()["status"] == "done"
    senders = client.get(f"/api/scan/{scan_job}/result").json()["senders"]
    assert {s["address"] for s in senders} == {"news@acme.com", "deals@shop.com", "friend@home.com"}

    # 3. Download the sender Excel.
    xlsx = client.get(f"/api/scan/{scan_job}/export.xlsx")
    assert xlsx.status_code == 200
    assert load_workbook(BytesIO(xlsx.content)).active["A1"].value == "Sender Address"

    # 4. Submit the delete-list (two bulk senders; keep the real person).
    sub = client.post("/api/delete-list", data={"text": "news@acme.com, deals@shop.com"})
    assert sub.json()["count"] == 2

    # 5. Preview (dry-run): nothing trashed yet.
    prev = client.post("/api/cleanup/preview").json()
    assert prev["would_trash"] == 4
    assert read.trashed == []

    # 6. Apply: real trash happens for exactly the 4 matching messages.
    apply_job = client.post("/api/cleanup/apply", json={"confirm": True}).json()["job_id"]
    status = client.get(f"/api/cleanup/{apply_job}").json()
    assert status["status"] == "done"
    assert status["result"]["would_trash"] == 4
    assert sorted(write.trashed) == ["1", "2", "3", "4"]

    # 7. Exit reports + cumulative ledger.
    assert client.get(f"/api/cleanup/{apply_job}/report.xlsx").status_code == 200
    assert client.get(f"/api/cleanup/{apply_job}/report.pdf").content[:4] == b"%PDF"
    ledger = {t["address"]: t["count"] for t in client.get("/api/ledger").json()["totals"]}
    assert ledger == {"news@acme.com": 2, "deals@shop.com": 2}
