from uuid import uuid4
import sqlite3

from pydantic import ValidationError
import pytest

from app.core.errors import ProjectError
from app.repositories.case import CaseRepository
from app.schemas.case import ReviewCommand
from app.schemas.task import TaskCreate
from test_tasks import records, make_task
from test_cases import candidate


def make_regression(config, checks, **overrides):
    content = dict(mode="regression", name="边界检查", configuration_id=config["id"], request_id=str(uuid4()),
                   case_ids=list(checks), versions={cid:2 for cid in checks})
    return TaskCreate(**(content | overrides))


@pytest.fixture
def batch(records, monkeypatch):
    tasks, project, config = records
    repo = CaseRepository(tasks.database_path)
    pid = project["id"]
    checks = {}
    for title in ["页数", "页数搜索", "详情"]:
        cid = candidate(repo, pid, title=title)
        repo.review(pid,cid,ReviewCommand(action="approve",version=1))
        with repo.connection() as db:
            case_id = db.execute("SELECT id FROM formal_cases WHERE candidate_id=?", (cid,)).fetchone()[0]
        checks[case_id] = {"project_id":pid,"case_id":case_id,"revision":1,
                           "verification_id":str(uuid4()),"node":f"tests/test_sample.py::test_{len(checks)}",
                           "sha256":"a"*64}
        repo.bind(pid,cid,1,checks[case_id])
    monkeypatch.setattr(tasks, "verification", lambda _:checks)
    return tasks,pid,config,checks


def test_schema_and_scope(batch):
    tasks,pid,config,checks = batch
    for fields in ({"case_ids":[]}, {"page_limit":2}, {"script":"test.py"}, {"mode":"explore"},
                   {"versions":{}}, {"headed":"true"}, {"name":"  "}, {"case_ids":["other"]}):
        with pytest.raises(ValidationError):
            make_regression(config, checks, **fields)
    alien = str(uuid4())
    with pytest.raises(ProjectError):
        tasks.submit(pid,make_regression(config, {alien:1}))
    assert tasks.list(pid) == []
    task, _ = tasks.submit(pid,make_regression(config,checks))
    assert task["page_limit"] is None and len(tasks.details(task)["cases"]) == 3
    assert tasks.submit(pid,make_task(config))[0]["mode"] == "explore"


def test_freeze_and_replay_request(batch):
    tasks,pid,config,checks = batch
    a,b,c = checks
    data = make_regression(config, {a:1,c:1}, case_ids=[a,c,a])
    row, _ = tasks.submit(pid,data)
    assert [x["case_id"] for x in tasks.details(row)["cases"]] == [a,c]
    with pytest.raises(ProjectError):
        tasks.submit(pid, make_regression(config, checks,request_id=data.request_id))
    with tasks.connection() as db,db:
        db.execute("UPDATE formal_cases SET version=version+1, content=json_set(content,'$.title','修订')")
    assert tasks.submit(pid,data)[1] is False
    with pytest.raises(ProjectError):
        tasks.submit(pid,make_regression(config,checks))
    assert tasks.details(row)["cases"][0]["title"] == "页数"
    with tasks.connection() as db,db:
        db.execute("""CREATE TRIGGER reject_second BEFORE INSERT ON regression_items WHEN NEW.position=1
                       BEGIN SELECT RAISE(ABORT,'模拟中断'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        tasks.submit(pid, make_regression(config, checks,versions={k:3 for k in checks}))
    assert len(tasks.list(pid)) == 1


def test_engine_boundary(tmp_path, records, monkeypatch):
    import json
    from pathlib import Path
    import subprocess
    from app.adapters.engine.workspace import EngineAdapter
    from app.adapters.engine.execution import ExecutionAdapter, run_path
    from app.adapters.engine.cases import verified_checks
    from app.services.task_worker import TaskWorker

    repo, project, cfg = records
    pid = project["id"]
    engine = EngineAdapter(Path(__file__).resolve().parents[2]/"proj")
    if not engine.python.exists():
        pytest.skip("引擎独立环境未安装")
    ws = engine._workspace(engine._call(["workspace","init","--workspace",str(tmp_path/"tmp"),"--json"]))
    engine.init_project(ws,project["code"],pid)
    monkeypatch.setattr(engine,"checked_workspace",lambda:ws)
    source = Path(ws.projects)/project["code"]/"tests/test_page.py"
    source.write_text("def test_limit(observe_value): assert observe_value('0',False,True)")
    cases = CaseRepository(repo.database_path)
    cid = candidate(cases,pid)
    cases.review(pid,cid,ReviewCommand(action="approve",version=1))
    with cases.connection() as db:
        fid = db.execute("SELECT id FROM formal_cases").fetchone()[0]
    args = [str(engine.python), "-m", "testpilot", "regression",project["code"],"--project-id",pid,
            "--url","http://localhost", "--no-auth", "--verify-case",fid,"--revision","1","--node",
            "tests/test_page.py::test_limit",*ws.arguments()]
    completed = subprocess.run(args,env=engine.environment(),cwd=engine.root,capture_output=True,timeout=30)
    assert completed.returncode == 1, completed.stderr[-300:]
    checks = verified_checks(engine,project,ws)
    cases.bind(pid,cid,1,checks[fid])
    repo.engine = engine
    repo.submit(pid,make_regression(cfg,checks))
    task = repo.details(repo.claim())
    repo.revalidate(task)
    worker = TaskWorker(repo,engine,60)
    monkeypatch.setattr(worker.adapter,"prepare",lambda *_:ws)
    worker.execute(task)
    final = repo.get(pid,task["id"])
    assert final["state"] == "completed" and final["result"] == "failed", dict(final)
    assert json.loads(final["counts"])["failed"] == 1
    adapter = ExecutionAdapter(engine)
    path = Path(ws.paths["runs"])/run_path(task)/"execution.json"
    real = json.loads(path.read_bytes())
    assert adapter.read_manifest(task,ws,1)["result"] == "failed"
    for change in (dict(mode="explore"),dict(report_path="../reports"),dict(selection_digest="bad"),
                   dict(execution_id=str(uuid4())),dict(result="passed"),dict(exit_code=0)):
        path.write_text(json.dumps(real|change))
        with pytest.raises(ProjectError):
            adapter.read_manifest(task,ws,1)
    path.write_text(json.dumps(real))
    report = Path(ws.paths["reports"])/real["report_path"]/"regression.json"
    from app.services.report import ReportService
    service = ReportService(repo,engine)
    detail = service.detail(pid,task["id"])
    assert detail["pass_rate"] == 0 and detail["executed"] == 1
    assert detail["results"][0]["observations"][0]["label"] == "0"
    with pytest.raises(ProjectError):
        service.detail(str(uuid4()),task["id"])
    with pytest.raises(ProjectError):
        service.artifact(pid,task["id"],"../other")
    source.write_text("def test_limit(): assert True")
    assert service.detail(pid,task["id"])["results"][0]["outcome"] == "failed"
    raw = json.loads(report.read_bytes())
    report.write_text(json.dumps(raw | {"items":[]}))
    assert service.detail(pid,task["id"])["file_status"] == "partial"
    with pytest.raises(ProjectError):
        adapter.read_manifest(task,ws,1)


def test_mixed_queue_and_changed_script(batch):
    from app.services.task_worker import TaskWorker
    tasks, pid, cfg, checks = batch
    first, _ = tasks.submit(pid, make_task(cfg))
    second, _ = tasks.submit(pid, make_regression(cfg, checks))
    assert tasks.claim()["id"] == first["id"] and not tasks.claim()
    tasks.cancel(pid,first["id"])
    tasks.finish(first,"cancelled")
    checks.pop(next(iter(checks)))
    TaskWorker(tasks, None, 30).execute(tasks.claim())
    final = tasks.get(pid, second["id"])
    assert final["state"] == "failed" and not final["run_path"]
    queued, _ = tasks.submit(pid, make_regression(cfg, checks))
    tasks.cancel(pid,queued["id"])
    assert not tasks.claim()


def test_regression_restart_and_cancel(batch, monkeypatch):
    from app.services.task_worker import TaskWorker
    tasks, pid, cfg, checks = batch
    row, _ = tasks.submit(pid, make_regression(cfg, checks))
    active = tasks.claim()
    monkeypatch.setattr("app.services.task_worker.recover_stopped", lambda *_:True)
    from types import SimpleNamespace
    from app.adapters.engine.workspace import EngineWorkspace
    engine = SimpleNamespace(checked_workspace=lambda: EngineWorkspace({"runs":"empty","reports":"empty"}))
    worker = TaskWorker(tasks, engine, 30)
    worker.recover(active)
    assert tasks.get(pid,row["id"])["state"] == "interrupted"
    row2, _ = tasks.submit(pid,make_regression(cfg,checks))
    tasks.claim()
    tasks.cancel(pid,row2["id"])
    assert tasks.finish(row2,"completed","passed")["state"] == "cancelled"


def test_result_classification():
    from app.adapters.engine.regression import classify, STATES
    base = dict.fromkeys(STATES,0)
    for result, counts in [("passed",dict(passed=2)), ("failed",dict(failed=1,passed=1)),
                           ("incomplete",dict(skipped=1,passed=1)), ("no_execution",dict(blocked=1)),
                           ("unavailable",dict(not_run=1))]:
        assert classify(base|counts)==result


def test_rerun_exact_and_preview(batch):
    from app.repositories.configuration import ConfigurationRepository
    from app.schemas.configuration import ConfigurationUpdate
    tasks,pid,config,checks=batch
    a,b,c = checks
    original,_=tasks.submit(pid,make_regression(config,{c:1,a:1},headed=True))
    tasks.cancel(pid,original["id"])
    preview=tasks.preview(pid,original["id"])
    assert [case["case_id"] for case in preview["cases"]] == [c,a]
    request=str(uuid4())
    ConfigurationRepository(tasks.database_path).update(pid,config["id"],ConfigurationUpdate(url="https://changed.test"))
    with pytest.raises(ProjectError):
        tasks.rerun(pid,original["id"],request,preview["confirmation"])
    fresh=tasks.preview(pid,original["id"])
    new,created=tasks.rerun(pid,original["id"],request,fresh["confirmation"])
    assert created and new["url"] != original["url"] and new["headed"] == 1
    assert [case["case_id"] for case in tasks.details(new)["cases"]] == [c,a]
    checks.pop(c)
    assert not tasks.rerun(pid,original["id"],request,fresh["confirmation"])[1]
    with pytest.raises(ProjectError):
        tasks.preview(pid,original["id"])
    assert len(tasks.list(pid)) == 2


def test_counts_denominator_and_partial(tmp_path, batch):
    import json
    from app.repositories.regression import checksum
    from app.services.report import ReportService
    from app.schemas.task import TaskResponse
    from types import SimpleNamespace
    repo,pid,cfg,checks = batch
    task,_ = repo.submit(pid, make_regression(cfg,checks))
    data = repo.details(task)
    ids = [str(uuid4()) for i in range(5)]
    data.update(cases=[{"case_id":key} for key in ids],report_path="sample/regression/20261226-123456_selected",
                report_completeness="complete", state="completed")
    service = ReportService(repo,None)
    names = [{"name":"report.html","id":"a"},{"name":"results.xml","id":"b"}]
    for states in (["passed","passed","failed","skipped","blocked"],["skipped"]*5,["not_run"]*5):
        counts = {key:states.count(key) for key in ("passed","failed","skipped","blocked","not_run")}
        data.update(counts=counts,report_completeness="partial" if counts["not_run"] else "complete")
        info = {"version":2,"execution_id":task["id"],"project_id":pid,"configuration_id":cfg["id"],
                "mode":"regression","selection_digest":task["selection_digest"],"report_path":data["report_path"],
                "counts":counts, "items":[{"case_id":cid,"outcome":result,"duration_ms":1,
                "observations":[], "reason":"<b>输入</b>"} for cid,result in zip(ids,states)]}
        (tmp_path / "regression.json").write_text(json.dumps(info))
        service.repository = SimpleNamespace(get=lambda *_:data, proof=lambda _:checksum(info))
        summary = service.regression({"task":TaskResponse(**data),"artifacts":names,"file_status":"available"},tmp_path)
        if counts["failed"]:
            assert summary["pass_rate"]==40 and summary["executed"]==3
        else:
            assert summary["executed"]==0 and not summary.get("pass_rate")
