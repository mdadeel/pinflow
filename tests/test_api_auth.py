"""APIKeyAuthMiddleware with API_KEY set: proper 401s, not 500s."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    from pinterest_automation.config.settings import settings
    from pinterest_automation.database import db as dbmod

    f = dbmod.make_session_factory(f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setattr(dbmod, "get_session_factory", lambda: f)
    monkeypatch.setattr(settings, "api_key", "test-key-not-secret")
    from pinterest_automation.dashboard.app import app
    return TestClient(app, raise_server_exceptions=False)


def test_missing_key_is_401(client):
    r = client.get("/api/pins")
    assert r.status_code == 401
    assert "Missing API key" in r.json()["detail"]


def test_wrong_key_is_401(client):
    r = client.get("/api/pins", headers={"X-API-Key": "nope"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid API key."


def test_right_key_passes(client):
    assert client.get("/api/pins", headers={"X-API-Key": "test-key-not-secret"}).status_code == 200


def test_health_is_exempt(client):
    assert client.get("/api/health").status_code == 200


def test_401_carries_cors_headers(client):
    r = client.get("/api/pins", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 401
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_bulk_requires_key(client):
    r = client.post("/api/pins/bulk", json={"action": "delete", "ids": [1]})
    assert r.status_code == 401
