from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import json

import pytest
from fastapi.testclient import TestClient

from app.adapters.engine.workspace import EngineAdapter
from app.core.errors import ProjectError
from app.main import create_app
from app.repositories.project import ProjectRepository
from app.schemas.project import ProjectCreate
from test_projects import project_app


def test_configuration_api(project_app, monkeypatch):
    settings, client = project_app
    project = client.post("/api/projects", json={"name": "Sample", "code": "sample"}).json()
    other = client.post("/api/projects", json={"name": "Other", "code": "other"}).json()
    path = f"/api/projects/{project['id']}/test-configurations"
    other_path = f"/api/projects/{other['id']}/test-configurations"
    data = {"name": " Dev ", "url": "https://example.test", "auth_mode": "storage_state"}
    assert client.get(path).json() == []
    response = client.post(path, json=data)
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["name"] == "Dev" and item["browser_channel"] == "default"
    second = client.post(path, json={**data, "name": "Prod"}).json()
    assert second["id"] != item["id"]
    assert client.post(other_path, json=data).status_code == 201
    assert client.post(path, json=data).status_code == 409
    detail = f"{path}/{item['id']}"
    assert client.get(detail).json() == item
    for bad in ({"name": ""}, {"url": "ftp://example.test"}, {"url": "http://secret:password@example.test"},
                {"url": "http://example.test:99999"}, {"browser_channel": "invalid"},
                {"auth_mode": "invalid"}, {"project_id": other["id"]}):
        result = client.patch(detail, json=bad)
        assert result.status_code == 422
        assert "secret" not in result.text and "password@example" not in result.text
    assert client.patch(detail, json={"name": "Prod"}).status_code == 409
    updated = client.patch(detail, json={"name": "Development", "description": "hello",
                                        "browser_channel": "chrome"}).json()
    for key in ("id", "project_id", "created_at"):
        assert updated[key] == item[key]
    assert updated["updated_at"] > item["updated_at"]
    wrong = f"{other_path}/{item['id']}"
    assert client.get(wrong).status_code == 404
    assert client.patch(wrong, json={"name": "wrong"}).status_code == 404
    assert client.get(wrong + "/auth-status").status_code == 404
    assert client.post("/api/projects/missing/test-configurations", json=data).status_code == 404
    pending = ProjectRepository(settings.database_path).reserve(ProjectCreate(name="Pending", code="pending"), "root")
    assert client.post(f"/api/projects/{pending['id']}/test-configurations", json=data).status_code == 409

    # Actual engine CLI and isolated local files.
    status_path = detail + "/auth-status"
    status = client.get(status_path).json()
    assert status["auth_state"] == "missing"
    ref = f"sample/{item['id']}/state.json"
    assert status["asset_path"] == ref
    file = Path(os.environ["TP_WORKSPACE"]) / ".local" / ref
    file.parent.mkdir(parents=True)
    file.write_text("bad", encoding="utf-8")
    assert client.get(status_path).json()["auth_state"] == "invalid"
    file.write_text('{"cookies":[{"name":"a","value":"secret","domain":"example.test","path":"/"}],"origins":[]}')
    status = client.get(status_path)
    assert status.json()["auth_state"] == "available"
    assert "secret" not in status.text and str(file) not in status.text
    assert client.get(f"{path}/{second['id']}/auth-status").json()["auth_state"] == "missing"

    anonymous = client.patch(detail, json={"auth_mode": "anonymous"}).json()
    with monkeypatch.context() as patch:
        patch.setattr(EngineAdapter, "auth_status", lambda *_: pytest.fail("anonymous must not call engine"))
        assert client.get(status_path).json()["auth_state"] == "anonymous"
    client.patch(detail, json={"auth_mode": "storage_state"})
    offline = settings.model_copy(update={"engine_root": settings.database_path.parent / "missing"})
    monkeypatch.setattr("app.main.load_settings", lambda: offline)
    restarted = TestClient(create_app())
    assert restarted.get(status_path).json()["auth_state"] == "unavailable"
    assert restarted.get(detail).json()["name"] == anonymous["name"]
    assert restarted.patch(detail, json={"description": "offline"}).status_code == 200
    assert len(restarted.get(path).json()) == 2


def test_concurrent_configuration_create(project_app):
    _, client = project_app
    project = client.post("/api/projects", json={"name": "Sample", "code": "sample"}).json()
    path = f"/api/projects/{project['id']}/test-configurations"
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda _: client.post(path, json={"name": "same", "url": "http://localhost"}).status_code,
                              range(2)))
    assert sorted(codes) == [201, 409]
    assert len(client.get(path).json()) == 1


@pytest.mark.parametrize("payload", [
    {"status": "ok", "errors": [], "project": "wrong", "configuration_id": "a", "asset_path": "x", "auth_state": "available"},
    {"status": "ok", "errors": [], "project": "sample", "configuration_id": "a",
     "asset_path": "sample/a/state.json", "auth_state": "unknown"},
])
def test_invalid_auth_protocol(tmp_path, monkeypatch, payload):
    adapter = EngineAdapter(tmp_path)
    monkeypatch.setattr(adapter, "_call", lambda args: payload)
    with pytest.raises(ProjectError):
        adapter.auth_status("sample", "a")
