"""Health & version endpoints (story 0.4)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "version" in body
    assert "uptime_seconds" in body


def test_version():
    r = client.get("/api/version")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "gmail-cleanup-web"
    assert "version" in body
