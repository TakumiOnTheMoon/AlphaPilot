from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint():
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ready_endpoint_returns_structured():
    client = TestClient(app)
    r = client.get("/ready")
    assert r.status_code == 200
    body = r.json()
    assert "database_reachable" in body
    assert "database_type" in body
