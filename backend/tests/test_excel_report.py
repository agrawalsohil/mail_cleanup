"""Excel sender report builder + download endpoint (Epic 4)."""

from io import BytesIO

from openpyxl import load_workbook

from app.reports.excel import build_sender_workbook
from conftest import FakeGmailClient


def _load(data: bytes):
    return load_workbook(BytesIO(data)).active


def test_workbook_has_headers_and_delete_column():
    data = build_sender_workbook([{"address": "a@b.com", "count": 5}])
    ws = _load(data)
    assert [c.value for c in ws[1]] == ["Sender Address", "Message Count", "Delete? (yes)"]


def test_workbook_rows_and_totals():
    senders = [{"address": "a@b.com", "count": 5}, {"address": "c@d.com", "count": 3}]
    ws = _load(build_sender_workbook(senders))
    # row1 header, row2/row3 data, row4 totals
    assert ws.cell(row=2, column=1).value == "a@b.com"
    assert ws.cell(row=2, column=2).value == 5
    assert ws.cell(row=4, column=1).value == "TOTAL"
    assert ws.cell(row=4, column=2).value == 8


def test_empty_senders_just_headers_and_zero_total():
    ws = _load(build_sender_workbook([]))
    assert ws.cell(row=2, column=1).value == "TOTAL"
    assert ws.cell(row=2, column=2).value == 0


def test_workbook_preselects_remembered():
    data = build_sender_workbook(
        [{"address": "a@b.com", "count": 1}, {"address": "c@d.com", "count": 2}],
        preselected={"a@b.com"},
    )
    ws = _load(data)
    assert ws.cell(row=2, column=3).value == "yes"           # remembered -> pre-ticked
    assert ws.cell(row=3, column=3).value in (None, "")      # not remembered -> blank


def test_export_preselects_previously_chosen_senders(auth_client):
    fake = FakeGmailClient(messages={"1": "News <news@acme.com>", "2": "Bob <bob@x.io>"})
    client = auth_client(fake)
    # User submits news@acme.com for deletion -> remembered.
    client.post("/api/delete-list", data={"text": "news@acme.com"})
    job_id = client.post("/api/scan").json()["job_id"]

    r = client.get(f"/api/scan/{job_id}/export.xlsx")
    ws = _load(r.content)
    rows = {
        ws.cell(row=i, column=1).value: ws.cell(row=i, column=3).value
        for i in range(2, ws.max_row + 1)
    }
    assert rows.get("news@acme.com") == "yes"      # auto-selected from memory
    assert rows.get("bob@x.io") in (None, "")      # never chosen -> blank


def test_export_endpoint(auth_client):
    fake = FakeGmailClient(messages={"1": "News <news@acme.com>", "2": "news@acme.com"})
    client = auth_client(fake)
    job_id = client.post("/api/scan").json()["job_id"]

    r = client.get(f"/api/scan/{job_id}/export.xlsx")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment" in r.headers["content-disposition"]
    ws = _load(r.content)  # body is a valid workbook
    assert ws.cell(row=2, column=1).value == "news@acme.com"
    assert ws.cell(row=2, column=2).value == 2
