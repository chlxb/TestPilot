from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from app.repositories.database import SCHEMA_VERSION
import subprocess
from threading import Barrier

from fastapi.testclient import TestClient
import pytest

from app.adapters.engine.workspace import EngineAdapter, EngineWorkspace
from app.core.config import load_settings
from app.core.errors import ProjectError
from app.main import create_app
from app.repositories.project import ProjectRepository
from app.schemas.project import ProjectCreate
from app.services.project import ProjectService


ENGINE = Path(__file__).resolve().parents[2] / "proj"


@pytest.fixture
def project_app(tmp_path, monkeypatch):
    for key in list(os.environ):
        if key.startswith("TP_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("TP_WORKSPACE", str(tmp_path / "工作 空间"))
    monkeypatch.setenv("TP_PROJECTS_DIR", str(tmp_path / "独立 项目"))
    database = tmp_path / "testpilot.db"
    settings = load_settings().model_copy(update={"database_path": database, "engine_root": ENGINE,
                                                   "api_prefix": "/api"})
    monkeypatch.setattr("app.main.load_settings", lambda: settings)
    return settings, TestClient(create_app())


def test_project_full_api(project_app, monkeypatch):
    settings, client = project_app
    assert client.get("/api/health").json() == {"status": "ok"}
    assert not settings.database_path.exists()
    assert client.get("/api/projects").json() == []
    assert settings.database_path.is_file()
    assets = Path(os.environ["TP_PROJECTS_DIR"])
    assert not assets.exists()
    payload = {"name": " IFEC 平台 ", "code": "ifec", "description": "功能测试"}
    result = client.post("/api/projects", json=payload)
    assert result.status_code == 201, result.text
    item = result.json()
    assert item["name"] == "IFEC 平台" and item["asset_path"] == "ifec" and item["state"] == "ready"
    project_id = item["id"]
    project = assets / "ifec"
    assert all((project / folder).is_dir() for folder in ("requirements", "cases", "tests", "pages"))
    assert json.loads((project / ".testpilot-project.json").read_text())["project_id"] == project_id
    with sqlite3.connect(settings.database_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("SELECT code, state FROM projects").fetchone() == ("ifec", "ready")
    assert client.post("/api/projects", json=payload).status_code == 409
    assert client.post("/api/projects", json={**payload, "code": "ifec_next"}).status_code == 201
    assert len(client.get("/api/projects", params={"q": "IFEC 平台"}).json()) == 2
    assert len(client.get("/api/projects", params={"q": "ifec_next"}).json()) == 1
    assert client.get("/api/projects", params={"q": "%' OR 1=1 --"}).json() == []
    detail = client.get(f"/api/projects/{project_id}").json()
    assert detail == item
    edited = client.patch(f"/api/projects/{project_id}", json={"name": "IFEC 功能测试", "description": ""})
    assert edited.status_code == 200
    updated = edited.json()
    assert updated["name"] == "IFEC 功能测试" and updated["description"] == ""
    for field in ("id", "code", "created_at", "asset_path"):
        assert updated[field] == item[field]
    assert updated["updated_at"] > item["updated_at"]
    assert client.patch(f"/api/projects/{project_id}", json={"code": "other"}).status_code == 422
    assert client.patch(f"/api/projects/{project_id}", json={"name": " "}).status_code == 422
    assert client.patch(f"/api/projects/{project_id}", json={"description": None}).status_code == 422
    assert client.get("/api/projects/missing").status_code == 404
    assert client.patch("/api/projects/missing", json={"name": "a"}).status_code == 404
    for code in ("../elsewhere", "IFEC", "a/b", ""):
        assert client.post("/api/projects", json={**payload, "code": code}).status_code == 422
    assert client.post("/api/projects", json={**payload, "name": " "}).status_code == 422
    offline = settings.model_copy(update={"engine_root": assets / "missing"})
    monkeypatch.setattr("app.main.load_settings", lambda: offline)
    restarted = TestClient(create_app())
    assert restarted.get(f"/api/projects/{project_id}").json() == updated
    assert restarted.get("/api/projects").status_code == 200
    assert restarted.post("/api/projects", json={"name": "new", "code": "new"}).status_code == 503


def test_retry_after_commit_error(project_app, monkeypatch):
    settings, client = project_app
    data = {"name": "IFEC", "code": "ifec"}
    with monkeypatch.context() as patch:
        patch.setattr(ProjectRepository, "complete", lambda *args: (_ for _ in ()).throw(sqlite3.OperationalError("test")))
        assert client.post("/api/projects", json=data).status_code == 503
    pending = client.get("/api/projects").json()[0]
    assert pending["state"] == "provisioning"
    path = Path(os.environ["TP_PROJECTS_DIR"]) / "ifec/tests/existing.txt"
    path.write_text("saved", encoding="utf-8")
    restarted = TestClient(create_app())
    with monkeypatch.context() as patch:
        patch.setenv("TP_PROJECTS_DIR", str(settings.database_path.parent / "changed"))
        assert restarted.post("/api/projects", json=data).json()["detail"]["code"] == "workspace_changed"
    assert restarted.post("/api/projects", json={**data, "name": "different"}).status_code == 409
    done = restarted.post("/api/projects", json=data)
    assert done.status_code == 201 and done.json()["id"] == pending["id"]
    assert path.read_text(encoding="utf-8") == "saved"
    assert len(restarted.get("/api/projects").json()) == 1


def test_unmanaged_project_conflict(project_app):
    _, client = project_app
    old = Path(os.environ["TP_PROJECTS_DIR"]) / "ifec"
    old.mkdir(parents=True)
    (old / "old.txt").write_text("existing", encoding="utf-8")
    data = {"name": "IFEC", "code": "ifec"}
    response = client.post("/api/projects", json=data)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "asset_conflict"
    assert (old / "old.txt").read_text(encoding="utf-8") == "existing"
    pending = client.get("/api/projects").json()[0]
    assert pending["state"] == "provisioning"
    old.rename(old.with_name("original"))
    assert client.post("/api/projects", json=data).json()["id"] == pending["id"]


def test_concurrent_create(tmp_path):
    class Engine:
        def workspace(self):
            return EngineWorkspace({"projects": str(tmp_path)})

        def init_project(self, workspace, code, project_id):
            barrier.wait(timeout=5)

    barrier = Barrier(2)
    repo = ProjectRepository(tmp_path / "db.sqlite")
    service = ProjectService(repo, Engine())
    data = ProjectCreate(name="IFEC", code="ifec")

    def create():
        try:
            return service.create(data)
        except ProjectError as error:
            return error.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: create(), range(2)))
    assert sum(item == 409 for item in results) == 1
    assert len(repo.list()) == 1 and repo.list()[0]["state"] == "ready"


@pytest.mark.parametrize("kind", ["invalid_json", "wrong_status", "timeout", "unavailable"])
def test_invalid_engine_response(tmp_path, monkeypatch, kind):
    def run(*args, **kwargs):
        assert kwargs["cwd"] == tmp_path
        assert kwargs["encoding"] == "utf-8"
        assert "PYTHONPATH" not in kwargs["env"]
        if kind == "timeout":
            raise subprocess.TimeoutExpired(args[0], 1)
        if kind == "unavailable":
            raise FileNotFoundError
        return subprocess.CompletedProcess(args[0], 1 if kind == "wrong_status" else 0,
            '{"status":"ok","errors":[]}' if kind == "wrong_status" else "invalid", "")
    monkeypatch.setenv("PYTHONPATH", "not-engine")
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ProjectError) as error:
        EngineAdapter(tmp_path).workspace()
    assert error.value.status == 503
