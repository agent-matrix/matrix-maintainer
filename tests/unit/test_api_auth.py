"""Write endpoints need MATRIX_API_TOKEN; CORS is read-only and explicit."""
from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

TOKEN = "t" * 40
EVENT = {"run_id": "r1", "repo": "agent-matrix/demo", "status": "ok"}


def _backend(monkeypatch, tmp_path, origins=""):
    monkeypatch.setenv("STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("STATUS_CORS_ORIGINS", origins)
    (tmp_path / "state").mkdir(exist_ok=True)
    import apps.backend.main as backend
    return TestClient(importlib.reload(backend).app)


@pytest.mark.parametrize("headers,expected", [
    ({}, 401),
    ({"Authorization": "Bearer wrong"}, 401),
    ({"X-Matrix-Token": ""}, 401),
    ({"Authorization": "Bearer " + TOKEN}, 200),
    ({"X-Matrix-Token": TOKEN}, 200),
    ({"Authorization": "Bearer " + TOKEN, "X-Matrix-Token": "wrong"}, 401),
])
def test_backend_event_requires_token(monkeypatch, tmp_path, headers, expected):
    monkeypatch.setenv("MATRIX_API_TOKEN", TOKEN)
    client = _backend(monkeypatch, tmp_path)
    assert client.post("/event", json=EVENT, headers=headers).status_code == expected


def test_write_api_disabled_without_configured_token(monkeypatch, tmp_path):
    monkeypatch.delenv("MATRIX_API_TOKEN", raising=False)
    client = _backend(monkeypatch, tmp_path)
    assert client.post("/event", json=EVENT, headers={"X-Matrix-Token": "anything"}).status_code == 503
    monkeypatch.setenv("MATRIX_API_TOKEN", "short")
    assert client.post("/event", json=EVENT, headers={"X-Matrix-Token": "short"}).status_code == 503


def test_reads_stay_public(monkeypatch, tmp_path):
    monkeypatch.delenv("MATRIX_API_TOKEN", raising=False)
    client = _backend(monkeypatch, tmp_path)
    assert client.get("/health").status_code == 200
    assert client.get("/status").status_code == 200


def test_maintainer_router_event_requires_token(monkeypatch, tmp_path):
    monkeypatch.setenv("MATRIX_API_TOKEN", TOKEN)
    client = _backend(monkeypatch, tmp_path)
    body = {**EVENT, "payload": {}}
    assert client.post("/maintainer/event", json=body).status_code == 401


def test_cors_is_explicit_and_read_only(monkeypatch, tmp_path):
    client = _backend(monkeypatch, tmp_path, origins="https://status.example.org, *")
    ok = client.get("/status", headers={"Origin": "https://status.example.org"})
    assert ok.headers.get("access-control-allow-origin") == "https://status.example.org"
    assert "access-control-allow-credentials" not in ok.headers
    evil = client.get("/status", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers
    pre = client.options("/event", headers={"Origin": "https://status.example.org",
                                            "Access-Control-Request-Method": "POST"})
    assert pre.status_code == 400  # POST is not allowed cross-origin


def test_control_api_write_routes_require_token(monkeypatch):
    pytest.importorskip("sqlalchemy")  # the app/ service installs it from requirements.txt
    from fastapi import FastAPI

    from app.api.routes import router
    from app.db.database import get_session

    monkeypatch.setenv("MATRIX_API_TOKEN", TOKEN)
    api = FastAPI()
    api.include_router(router)
    api.dependency_overrides[get_session] = lambda: None  # auth must reject before any DB use
    client = TestClient(api)
    proposal = {"repo": "r", "hypothesis": "faster", "baseline_score": 1.0, "candidate_score": 2.0}
    assert client.post("/event", json=EVENT).status_code == 401
    assert client.post("/dispatch", json={"repo": "r", "issue": "i"}).status_code == 401
    assert client.post("/improvements/evaluate", json=proposal).status_code == 401
    ok = client.post("/improvements/evaluate", json=proposal, headers={"X-Matrix-Token": TOKEN})
    assert ok.status_code == 200


SECRET_EVENT = {**EVENT, "details": "fixture_secret_details", "payload": {"log": "fixture_secret_log"}}


def test_public_status_and_ws_carry_only_the_projection(monkeypatch, tmp_path):
    monkeypatch.setenv("MATRIX_API_TOKEN", TOKEN)
    client = _backend(monkeypatch, tmp_path)
    with client.websocket_connect("/ws") as ws:
        assert client.post("/event", json=SECRET_EVENT, headers={"X-Matrix-Token": TOKEN}).status_code == 200
        live = ws.receive_json()
    assert set(live) == {"repo", "status", "updated"}
    status = client.get("/status").json()
    assert "fixture_secret" not in str(status) and "fixture_secret" not in str(live)
    assert status["actions"][-1]["repo"] == "agent-matrix/demo"


def test_persisted_events_are_projected_after_restart(monkeypatch, tmp_path):
    monkeypatch.setenv("MATRIX_API_TOKEN", TOKEN)
    client = _backend(monkeypatch, tmp_path)
    client.post("/event", json=SECRET_EVENT, headers={"X-Matrix-Token": TOKEN})
    with _backend(monkeypatch, tmp_path) as restarted:   # startup reloads stored events
        status = restarted.get("/status").json()
    assert status["actions"] and "fixture_secret" not in str(status)
    assert set(status["actions"][-1]) == {"repo", "status", "updated"}


@pytest.mark.parametrize("path", ["/maintainer/runs", "/maintainer/tasks", "/maintainer/events",
                                  "/maintainer/health_scans"])
def test_raw_maintainer_records_need_the_token(monkeypatch, tmp_path, path):
    monkeypatch.setenv("MATRIX_API_TOKEN", TOKEN)
    client = _backend(monkeypatch, tmp_path)
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get(path, headers={"X-Matrix-Token": TOKEN}).status_code == 200
    monkeypatch.delenv("MATRIX_API_TOKEN")
    assert client.get(path, headers={"X-Matrix-Token": TOKEN}).status_code == 503
