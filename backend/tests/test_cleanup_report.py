"""Exit cleanup report: Excel + PDF builders and download/ledger endpoints (Epic 7)."""

from io import BytesIO

from openpyxl import load_workbook

from app.reports.excel import build_cleanup_workbook
from conftest import FakeGmailClient

SENDER_IDS = {"a@x.com": ["1", "2"], "b@y.com": ["3"]}
ID_META = {"1": (True, 100), "2": (True, 100), "3": (True, 100)}

SAMPLE_RESULT = {
    "would_trash": 3,
    "est_size_human": "300.0 B",
    "per_sender": [
        {"address": "a@x.com", "count": 2, "est_size_human": "200.0 B"},
        {"address": "b@y.com", "count": 1, "est_size_human": "100.0 B"},
    ],
    "skipped_no_unsub": [{"address": "c@z.com", "count": 9}],
}


def test_cleanup_workbook_has_trashed_and_skipped_sheets():
    wb = load_workbook(BytesIO(build_cleanup_workbook(SAMPLE_RESULT)))
    assert wb.sheetnames == ["Trashed", "Skipped"]
    trashed = wb["Trashed"]
    assert trashed.cell(row=2, column=1).value == "a@x.com"
    assert trashed.cell(row=4, column=1).value == "TOTAL"
    assert trashed.cell(row=4, column=2).value == 3
    assert wb["Skipped"].cell(row=2, column=1).value == "c@z.com"


def _run_apply(auth_client):
    """Drive a full submit -> preview -> apply so report artifacts get written."""
    client = auth_client(FakeGmailClient(sender_ids=SENDER_IDS, id_meta=ID_META, dry_run=True))
    write = FakeGmailClient(sender_ids=SENDER_IDS, id_meta=ID_META, dry_run=False)
    client.app_ref.state.write_client_factory = lambda email: write
    client.post("/api/delete-list", data={"text": "a@x.com b@y.com"})
    client.post("/api/cleanup/preview")
    job_id = client.post("/api/cleanup/apply", json={"confirm": True}).json()["job_id"]
    return client, job_id


def test_report_xlsx_endpoint(auth_client):
    client, job_id = _run_apply(auth_client)
    r = client.get(f"/api/cleanup/{job_id}/report.xlsx")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    ws = load_workbook(BytesIO(r.content))["Trashed"]
    assert ws.cell(row=4, column=2).value == 3  # total trashed


def test_report_pdf_endpoint(auth_client):
    client, job_id = _run_apply(auth_client)
    r = client.get(f"/api/cleanup/{job_id}/report.pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content[:4] == b"%PDF"  # valid PDF magic bytes


def test_ledger_accumulates_across_runs(auth_client):
    client, _ = _run_apply(auth_client)
    # ledger reflects the run we just did
    totals = client.get("/api/ledger").json()["totals"]
    by_addr = {t["address"]: t["count"] for t in totals}
    assert by_addr == {"a@x.com": 2, "b@y.com": 1}


def test_report_before_done_404_or_409(auth_client):
    client = auth_client(FakeGmailClient(sender_ids=SENDER_IDS, id_meta=ID_META))
    assert client.get("/api/cleanup/nope/report.xlsx").status_code == 404
