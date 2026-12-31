from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import time

import pytest

from app.core.errors import ProjectError
from app.repositories.project import ProjectRepository
from app.repositories.configuration import ConfigurationRepository
from app.repositories.task import TaskRepository
from app.schemas.project import ProjectCreate
from app.schemas.configuration import ConfigurationCreate, ConfigurationUpdate
from app.schemas.task import TaskCreate
from app.services.task_worker import TaskWorker


@pytest.fixture
def records(tmp_path):
    path = tmp_path / "db.sqlite"
    projects = ProjectRepository(path)
    project = projects.complete(projects.reserve(ProjectCreate(name="Sample", code="sample"), "root")["id"])
    config = ConfigurationRepository(path).create(project["id"], ConfigurationCreate(name="Test", url="https://example.test"))
    return TaskRepository(path), project, config


def make_task(config, request_id=None):
    return TaskCreate(request_id=request_id or str(uuid4()), configuration_id=config["id"], name=" Test ")


def test_tasks_snapshot_and_queue(records):
    repo, project, config = records
    pid = project["id"]
    data = make_task(config)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: repo.submit(pid, data), range(2)))
    assert sorted(created for _, created in results) == [False, True]
    first = results[0][0]
    with pytest.raises(ProjectError):
        repo.submit(pid, data.model_copy(update={"name": "other"}))
    ConfigurationRepository(repo.database_path).update(pid, config["id"], ConfigurationUpdate(url="https://second.test"))
    second, _ = repo.submit(pid, make_task(config))
    assert first["url"] == "https://example.test"
    assert second["url"] == "https://second.test"
    assert repo.claim()["id"] == first["id"]
    assert repo.claim() is None
    assert repo.cancel(pid, first["id"])["state"] == "cancelling"
    assert repo.finish(first, "completed", "findings")["state"] == "cancelled"
    assert repo.finish(first, "failed")["state"] == "cancelled"
    assert repo.cancel(pid, second["id"])["state"] == "cancelled"
    new, _ = repo.rerun(pid, first["id"], str(uuid4()))
    assert new["rerun_of"] == first["id"] and new["url"] == second["url"]
    assert repo.claim()["id"] == new["id"]
    assert repo.claim() is None


def test_worker_serial_fake(records):
    repo, project, config = records
    first, _ = repo.submit(project["id"], make_task(config))
    second, _ = repo.submit(project["id"], make_task(config))
    worker = TaskWorker(repo, object(), 1)
    def execute(task):
        assert repo.claim() is None
        repo.finish(task, "completed", "no_findings")
    worker.execute = execute
    worker.start()
    try:
        deadline = time.monotonic() + 3
        while repo.get(project["id"], second["id"])["state"] != "completed" and time.monotonic() < deadline:
            time.sleep(.02)
        assert repo.get(project["id"], first["id"])["state"] == "completed"
        assert repo.get(project["id"], second["id"])["state"] == "completed"
    finally:
        worker.stop()


def test_v2_migration(tmp_path):
    import sqlite3
    from app.repositories.database import SCHEMA_VERSION, PROJECT_SCHEMA, CONFIGURATION_SCHEMA
    path = tmp_path / "v2.db"
    with sqlite3.connect(path) as connection:
        connection.execute(PROJECT_SCHEMA)
        connection.execute(CONFIGURATION_SCHEMA)
        connection.execute("INSERT INTO projects VALUES ('p','sample','Sample','','a','a','ready',NULL)")
        connection.execute("INSERT INTO test_configurations VALUES ('c','p','Config','http://localhost','default','anonymous','','a','a')")
        connection.execute("PRAGMA user_version=2")
    repository = TaskRepository(path)
    assert repository.list("p") == []
    assert ConfigurationRepository(path).get("p", "c")["name"] == "Config"
    with repository.connection() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_report_paths(records, tmp_path, monkeypatch):
    import json
    from app.adapters.engine.workspace import EngineWorkspace
    from app.adapters.engine.execution import workspace_keys, ExecutionAdapter
    from app.services.report import ReportService
    repo, project, config = records
    task, _ = repo.submit(project["id"], make_task(config))
    repo.claim()
    workspace = EngineWorkspace({name: str(tmp_path / name) for name in ("workspace","runs","reports","local","projects")})
    keys = workspace_keys(workspace)
    run = f'sample/explore/run-{task["id"]}'
    repo.record_execution(task, "{}", keys, run)
    relative = "sample/explore/20261223-100000_entry"
    report = tmp_path / "reports" / relative
    report.mkdir(parents=True)
    (report / ".testpilot-execution.json").write_text(json.dumps({"version":1,"execution_id":task["id"],"project":"sample","configuration_id":config["id"],"mode":"explore","report_path":relative}))
    (report / "report.html").write_text("<script>bad</script>")
    (report / "results.xml").write_text("<testsuites/>")
    (report / "page-1.png").write_bytes(b"png")
    (report / "explore.json").write_text(json.dumps({"pages": [{"title": "<script>", "issues": ["error"], "image": "page-1.png"}]}))
    manifest = {"report_path": relative, "browser_channel": "chrome", "pages": 1, "issue_count": 1}
    repo.finish(task, "completed", "findings", manifest=manifest)
    class Engine:
        def checked_workspace(self):
            return workspace
    service = ReportService(repo, Engine())
    assert len(service.list(project["id"])) == 1
    detail = service.detail(project["id"], task["id"])
    assert detail["issue_count"] == 1
    assert detail["pages"][0]["title"] == "<script>"
    item = next(item for item in detail["artifacts"] if item["name"] == "page-1.png")
    assert service.artifact(project["id"], task["id"], item["id"])[0] == report / "page-1.png"
    with pytest.raises(ProjectError):
        service.artifact(project["id"], task["id"], "../secret")
    (report / "page-1.png").unlink()
    (report / "page-1.png").symlink_to(tmp_path / "secret")
    with pytest.raises(ProjectError):
        service.artifact(project["id"], task["id"], item["id"])
    with pytest.raises(ProjectError):
        service.detail("other", task["id"])
    bad = EngineWorkspace({**workspace.paths, "reports": str(tmp_path / "other")})
    monkeypatch.setattr(Engine, "checked_workspace", lambda _: bad)
    assert service.detail(project["id"], task["id"])["file_status"] == "unavailable"


def test_recovery_waits_then_interrupted(records, monkeypatch):
    repo, project, config = records
    first, _ = repo.submit(project["id"], make_task(config))
    second, _ = repo.submit(project["id"], make_task(config))
    active = repo.claim()
    repo.record_execution(active, '{"pid":123}', {"workspace":"w","runs":"r","reports":"p"}, "run")
    class Engine:
        def checked_workspace(self):
            raise ProjectError(503, "engine_unavailable", "引擎不可用")
    worker = TaskWorker(repo, Engine(), 1)
    monkeypatch.setattr("app.services.task_worker.recover_stopped", lambda *_: False)
    worker.recover(repo.get(project["id"], first["id"]))
    assert repo.claim() is None
    assert repo.get(project["id"], first["id"])["diagnostic_code"] == "recovering"
    monkeypatch.setattr("app.services.task_worker.recover_stopped", lambda *_: True)
    worker.recover(repo.get(project["id"], first["id"]))
    assert repo.get(project["id"], first["id"])["state"] == "interrupted"
    assert repo.claim()["id"] == second["id"]


def test_recovery_process_identity(monkeypatch):
    import json
    from app.adapters.engine import process
    killed = []
    monkeypatch.setattr(process, "PLATFORM", "posix")
    identity = json.dumps({"pid":123,"group":123,"platform":"posix","start":"old"})
    monkeypatch.setattr(process, "posix_identity", lambda _: {"start":"new","group":123,"command":"other"})
    monkeypatch.setattr(process.signal, "SIGKILL", 9, raising=False)
    monkeypatch.setattr(process.os, "killpg", lambda *args: killed.append(args), raising=False)
    assert process.recover_stopped(identity, "task")
    assert not killed
    monkeypatch.setattr(process, "posix_identity", lambda _: {"start":"old","group":123,"command":"--execution-id task"})
    monkeypatch.setattr(process, "group_active", lambda _: False)
    assert process.recover_stopped(identity, "task")
    assert killed[0][0] == 123

    class Job:
        handle = True
        def __init__(self, _): pass
        def active(self): return False
        def terminate(self): killed.append("job")
        def close(self): pass
    monkeypatch.setattr(process, "PLATFORM", "nt")
    monkeypatch.setattr(process, "WindowsJob", Job, raising=False)
    monkeypatch.setattr(process, "windows_start", lambda _: 19, raising=False)
    identity = json.dumps({"pid":123,"platform":"nt","job":"Local\\TestPilot-task","start":19})
    assert process.recover_stopped(identity, "task")
    assert killed[-1] == "job"


def test_execution_manifest_validation(records, tmp_path):
    import json
    from app.adapters.engine.workspace import EngineWorkspace
    from app.adapters.engine.execution import ExecutionAdapter, run_path
    repo, project, config = records
    task, _ = repo.submit(project["id"], make_task(config))
    workspace = EngineWorkspace({name: str(tmp_path / name) for name in ("workspace","runs","reports","local","projects")})
    run = tmp_path / "runs" / run_path(task)
    run.mkdir(parents=True)
    relative = "sample/explore/20261223-100000_entry"
    report = tmp_path / "reports" / relative
    report.mkdir(parents=True)
    (report / ".testpilot-execution.json").write_text(json.dumps({"version":1,"execution_id":task["id"],"project":"sample","configuration_id":config["id"],"mode":"explore","report_path":relative}))
    manifest = {"version":1,"execution_id":task["id"],"project":"sample","configuration_id":config["id"],
                "mode":"explore","run_path":run_path(task),"report_path":relative,"phase":"finished",
                "browser_channel":"chrome","exit_code":0,"result":"no_findings","pages":1,"issue_count":0}
    file = run/"execution.json"
    file.write_text(json.dumps(manifest))
    adapter = ExecutionAdapter(None)
    assert adapter.read_manifest(task,workspace,0)["phase"] == "failed"
    (report/"explore.json").write_text(json.dumps({"collection_complete": True, "pages":[{"issues":[]}]}))
    (report/"report.html").write_text("<html/>")
    (report/"results.xml").write_text("<testsuites/>")
    assert adapter.read_manifest(task,workspace,0)["phase"] == "finished"
    assert adapter.read_manifest(task,workspace,1)["phase"] == "failed"
    (report / ".testpilot-execution.json").write_text("{}")
    with pytest.raises(ProjectError):
        adapter.read_manifest(task,workspace,0)
    file.write_text(json.dumps({**manifest,"report_path":"../other"}))
    with pytest.raises(ProjectError):
        adapter.read_manifest(task,workspace,0)


@pytest.mark.parametrize("headed", [False, True])
def test_task_display_mode(records, monkeypatch, headed):
    from app.adapters.engine.execution import ExecutionAdapter
    from app.adapters.engine.workspace import EngineAdapter, EngineWorkspace
    from app.schemas.task import TaskResponse

    repo, project, config = records
    pid = project["id"]
    data = make_task(config).model_copy(update={"headed": headed})
    row, _ = repo.submit(pid, data)
    assert TaskResponse(**dict(row)).headed is headed
    with pytest.raises(ProjectError) as conflict:
        repo.submit(pid, data.model_copy(update={"headed": not headed}))
    assert conflict.value.status == 409
    repo.cancel(pid, row["id"])
    rerun, _ = repo.rerun(pid, row["id"], str(uuid4()))
    assert bool(rerun["headed"]) is headed
    monkeypatch.setattr("app.adapters.engine.execution.ManagedProcess", lambda argv, *_: argv)
    command = ExecutionAdapter(EngineAdapter(repo.database_path.parent)).launch(
        rerun, EngineWorkspace({key: "tmp" for key in ("workspace", "projects", "reports", "runs", "local")}))
    assert ("--headed" in command) is headed


def test_migrate_headless_tasks_from_v3(records):
    repo, project, config = records
    task, _ = repo.submit(project["id"], make_task(config))
    with repo.connection() as connection, connection:
        connection.execute("ALTER TABLE test_tasks DROP COLUMN headed")
        connection.execute("PRAGMA user_version=3")
    assert repo.get(project["id"], task["id"])["headed"] == 0


def test_v5_rebuild_snapshot_and_restore(records, tmp_path, monkeypatch):
    import sqlite3
    from app.repositories import database
    repo, project, config = records
    pid = project["id"]
    old, _ = repo.submit(pid, make_task(config).model_copy(update={"headed":True}))
    repo.claim()
    repo.finish(old, "completed", "no_findings", manifest={"report_path":"sample/explore/report"})
    queued, _ = repo.rerun(pid, old["id"], str(uuid4()))
    path = tmp_path / "upgrade.db"
    copy = TaskRepository(path)
    with repo.connection() as db, sqlite3.connect(path) as dest:
        db.backup(dest)
        dest.execute("PRAGMA user_version=5")
        dest.execute("DROP TABLE regression_items")
        for col in ("request_digest", "selection_digest", "counts"):
            dest.execute(f"ALTER TABLE test_tasks DROP COLUMN {col}")
    with monkeypatch.context() as m:
        m.setattr(database, "REGRESSION_TASK_SCHEMA", "invalid")
        with pytest.raises(sqlite3.DatabaseError):
            copy.list(pid)
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 5
        assert db.execute("SELECT count(*) FROM test_tasks").fetchone()[0] == 2
    for _ in range(2):
        assert copy.get(pid, old["id"])["report_path"] == "sample/explore/report"
        assert copy.get(pid, queued["id"])["rerun_of"] == old["id"]
        assert copy.get(pid, queued["id"])["headed"] == 1
    assert copy.claim()["id"] == queued["id"]
    assert repo.get(pid, queued["id"])["state"] == "queued"
