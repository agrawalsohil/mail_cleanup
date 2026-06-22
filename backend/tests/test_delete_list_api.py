"""Delete-list submission endpoint (story 5.4) — paste, .txt, .xlsx all normalize alike."""

from io import BytesIO

from openpyxl import Workbook

from conftest import FakeGmailClient


def _client(auth_client):
    return auth_client(FakeGmailClient())


def test_submit_pasted_text(auth_client):
    client = _client(auth_client)
    r = client.post("/api/delete-list", data={"text": "a@x.com, bad, b@y.com"})
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 2
    assert set(body["sample"]) == {"a@x.com", "b@y.com"}
    assert body["invalid"] == ["bad"]


def test_submit_txt_file(auth_client):
    client = _client(auth_client)
    files = {"file": ("list.txt", b"one@x.com\ntwo@y.com", "text/plain")}
    r = client.post("/api/delete-list", files=files)
    assert r.json()["count"] == 2


def test_submit_xlsx_file(auth_client):
    client = _client(auth_client)
    wb = Workbook()
    ws = wb.active
    ws.append(["sender address", "message count", "delete? (yes)"])
    ws.append(["del@x.com", 5, "yes"])
    ws.append(["keep@y.com", 3, ""])
    buf = BytesIO()
    wb.save(buf)
    files = {"file": ("senders.xlsx", buf.getvalue(),
                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = client.post("/api/delete-list", files=files)
    assert r.json()["count"] == 1
    assert r.json()["sample"] == ["del@x.com"]


def test_stored_list_is_retrievable_and_persists(auth_client):
    client = _client(auth_client)
    client.post("/api/delete-list", data={"text": "a@x.com b@y.com"})
    r = client.get("/api/delete-list")
    assert r.json()["count"] == 2


def test_empty_submission_400(auth_client):
    client = _client(auth_client)
    assert client.post("/api/delete-list").status_code == 400


def test_unknown_extension_400(auth_client):
    client = _client(auth_client)
    files = {"file": ("list.pdf", b"a@x.com", "application/pdf")}
    assert client.post("/api/delete-list", files=files).status_code == 400
