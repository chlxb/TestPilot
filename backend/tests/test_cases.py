import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.adapters.engine.workspace import EngineWorkspace
from app.core.errors import ProjectError
from app.services.case import CaseService


def test_cases_isolate_project_and_merge_latest_observation(tmp_path):
    from app.repositories.project import ProjectRepository
    from app.repositories.configuration import ConfigurationRepository
    from app.repositories.task import TaskRepository
    from app.schemas.configuration import ConfigurationCreate
    from app.schemas.project import ProjectCreate
    from app.schemas.task import TaskCreate
    path = tmp_path / "cases.db"
    projects = ProjectRepository(path)
    project = projects.complete(projects.reserve(ProjectCreate(name="Demo", code="sample"), "root")["id"])
    repo = TaskRepository(path)
    root = tmp_path / "sample"
    folder = root / "cases" / "explore"
    folder.mkdir(parents=True)
    marker = root / ".testpilot-project.json"
    marker.write_text(json.dumps({"project": "sample", "project_id": project["id"]}))
    tasks = []
    for status in ("mismatch", "matched"):
        cfg = ConfigurationRepository(path).create(project["id"], ConfigurationCreate(name=status, url="http://localhost"))
        task, _ = repo.submit(project["id"], TaskCreate(name=status, configuration_id=cfg["id"], request_id=str(uuid4())))
        repo.claim()
        repo.finish(task, "completed", "no_findings", manifest={"report_path": "sample/explore/demo"})
        tasks.insert(0, task)
        case = {"title": "搜索", "steps": "输入标识", "path": "/#/projects", "expected": "显示结果",
                "observed": "实际结果", "outcome": status, "kind": "interaction", "page": 1}
        (folder / f'{task["id"]}.json').write_text(json.dumps({
            "version": 1, "project_id": project["id"], "task_id": task["id"], "cases": [case]}))
    service = CaseService(projects, repo,
                          SimpleNamespace(_call=lambda args: {"items": [], "invalid": [], "project_id": project["id"]},
                                          _require_ok=lambda _: None,
                                          checked_workspace=lambda: SimpleNamespace(projects=str(tmp_path), arguments=lambda: [])))
    result = service.list(project["id"])
    assert len(result["items"]) == 1 and result["items"][0]["observations"] == 2
    assert result["items"][0]["outcome"] == "matched"
    with repo.connection() as db, db:
        db.execute("UPDATE case_candidates SET draft=json_set(draft,'$.module','自定义')")
    assert service.list(project["id"])["items"][0]["module"] == "自定义"
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.cases import case_router
    app = FastAPI()
    app.include_router(case_router(service))
    @app.exception_handler(ProjectError)
    async def handle(_, ex):
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=ex.status, content=ex.detail)
    client = TestClient(app)
    base = f"/projects/{project['id']}/test-cases"
    found = client.get(base, params={"module": "自定义", "q": "搜索"}).json()["items"][0]
    detail = base + "/" + found["id"]
    assert client.get(detail).json()["sources"][0]["task_id"] == tasks[0]["id"]
    assert client.get(base, params={"state": "rejected"}).json()["items"] == []
    assert client.post(detail + "/reviews", json={"action": "approve", "version": 0}).status_code == 422
    assert client.post(detail + "/reviews", json={"action": "approve", "version": 1}).status_code == 200
    assert client.post(detail + "/reviews", json={"action": "approve", "version": 1}).status_code == 409
    assert client.get(detail).json()["history"][0]["action"] == "approve"
    assert "待关联" in client.get(base).json()["items"][0]["unavailable_reason"]
    with pytest.raises(ProjectError) as exc:
        service.list(str(uuid4()))
    assert exc.value.status == 404
    (folder / f'{tasks[0]["id"]}.json').write_text('{"invalid": true}')
    assert service.list(project["id"])["invalid_files"] == 1
    again = service.list(project["id"])["items"][0]
    assert again["observations"] == 2 and again["sources"][0]["task_id"] == tasks[0]["id"]
    bundle_path = folder / f'{tasks[1]["id"]}.json'
    data = json.loads(bundle_path.read_text())
    data["project_id"] = str(uuid4())
    bundle_path.write_text(json.dumps(data))
    assert service.list(project["id"])["invalid_files"] == 2
    bundle_path.unlink()
    bundle_path.symlink_to(tmp_path / ".testpilot-project.json")
    assert service.list(project["id"])["invalid_files"] == 2
    marker.write_text('{}')
    with pytest.raises(ProjectError):
        service.list(project["id"])


def test_suggested_classification():
    from app.repositories.case import initial_draft
    entry = dict(title="页数上下界", path="/#/execution/explore", steps="输入 0", expected="无效")
    draft = initial_draft(entry)
    assert draft["module"] == "探索测试" and draft["types"] == ["边界值", "输入校验"]
    assert initial_draft(dict(entry, path="/unknown"))["module"] == "待分类"
    assert initial_draft(dict(entry, path="/#/projects", title="项目搜索"))["types"] == ["功能", "搜索"]
    assert initial_draft(dict(entry, module="表单", types=["人工"]))["types"] == ["人工"]


@pytest.fixture
def review_db(tmp_path):
    from app.repositories.case import CaseRepository
    from app.repositories.project import ProjectRepository
    from app.schemas.project import ProjectCreate
    path = tmp_path / "review.db"
    projects = ProjectRepository(path)
    pid = projects.reserve(ProjectCreate(name="Review", code="review"), "root")["id"]
    projects.complete(pid)
    return CaseRepository(path), pid


def candidate(repo, pid, **changes):
    entry = dict(title="搜索", steps="输入关键词", expected="显示结果", kind="interaction", path="/#/projects")
    with repo.connection() as db, db:
        return repo.identify(db, pid, entry | changes)


def test_review_decisions(review_db):
    from app.schemas.case import ReviewCommand
    repo, pid = review_db
    cid = candidate(repo, pid)
    def decide(action, version, reason=""):
        return repo.review(pid, cid, ReviewCommand(action=action, version=version, reason=reason))

    with pytest.raises(ProjectError):
        decide("reject", 1)
    assert decide("reject", 1, "范围外")["state"] == "rejected"
    assert decide("restore", 2)["state"] == "pending"
    assert decide("return", 3, "补步骤")["state"] == "returned"
    assert decide("submit", 4)["state"] == "pending"
    assert decide("approve", 5)["state"] == "approved"
    with pytest.raises(ProjectError) as conflict:
        decide("approve", 5)
    assert conflict.value.status == 409
    assert repo.history(pid, cid)[-1]["reason"] == "范围外"
    assert not repo.history("other", cid)
    with pytest.raises(ProjectError) as missing:
        repo.review("other", cid, ReviewCommand(action="approve", version=6))
    assert missing.value.status == 404
    with repo.connection() as db:
        assert db.execute("SELECT count(*) FROM formal_cases").fetchone()[0] == 1


def test_revision_identity_and_merge(review_db):
    from app.schemas.case import ReviewCommand
    repo, pid = review_db
    def approve(cid, version=1):
        repo.review(pid, cid, ReviewCommand(action="approve", version=version))
        with repo.connection() as db:
            return db.execute("SELECT * FROM formal_cases WHERE project_id=?", (pid,)).fetchone()

    a = candidate(repo, pid)
    case = approve(a)
    assert candidate(repo, pid, observed="另一个结果", scenario_key="lookup") == a
    with repo.connection() as db, db:
        db.execute("INSERT INTO case_bindings VALUES(?,?,?,?)", (pid, case["id"], "test.py::test_a", "{}"))
    b = candidate(repo, pid, expected="显示前十条结果", scenario_key="lookup")
    assert b != a
    with repo.connection() as db:
        assert db.execute("SELECT related_id FROM case_candidates WHERE id=?", (b,)).fetchone()[0] == a
    revised = approve(b)
    assert revised["id"] == case["id"] and revised["revision"] == 2
    with repo.connection() as db:
        assert not db.execute("SELECT * FROM case_bindings").fetchall()
    other = candidate(repo, pid, expected="未登录时提示身份验证")
    repo.review(pid, other, ReviewCommand(version=1, action="link", related_id=b, related_version=2))
    assert approve(other, 2)["id"] == case["id"]
    assert candidate(repo, pid, expected="未登录时提示身份验证") == other
    assert repo.history(pid, a)[0]["content"]["expected"] == "显示结果"


def test_verified_catalog_rejects_untrusted_references(tmp_path):
    from hashlib import sha256
    from app.adapters.engine.cases import verified_checks
    project = {"code": "sample", "id": str(uuid4())}
    root = tmp_path / "sample"
    (root / "tests").mkdir(parents=True)
    (root / ".testpilot-project.json").write_text(json.dumps({"project": project["code"], "project_id": project["id"]}))
    script = root / "tests/test_pages.py"
    script.write_text("raise AssertionError('must not import')")
    record = {"case_id": str(uuid4()), "project_id": project["id"], "revision": 1,
              "node": "tests/test_pages.py::test_page", "script": "tests/test_pages.py",
              "sha256": sha256(script.read_bytes()).hexdigest(), "report": "sample/regression/20261225-123456_full",
              "outcome": "passed", "verification_id": str(uuid4())}
    response = {"status": "ok", "items": [record], "invalid": [], "project_id": project["id"]}
    def query(args):
        assert args[:2] == ["regression", "sample"] and "--catalog" in args and "--node" not in args
        return response
    engine = SimpleNamespace(_call=query, _require_ok=lambda _: None)
    ws = SimpleNamespace(projects=str(tmp_path), arguments=lambda: [])
    assert verified_checks(engine, project, ws)[record["case_id"]] == record
    for bad in ({"node": "tests/test_pages.py::test_page;anything"}, {"project_id": str(uuid4())},
                {"node": "tests/../test_pages.py::test_page"}, {"sha256": "0" * 64}, {"verification_id": ""}):
        response["items"] = [record | bad]
        with pytest.raises(ProjectError):
            verified_checks(engine, project, ws)
    response["items"] = [record]
    script.rename(root / "original.py")
    script.symlink_to(root / "original.py")
    with pytest.raises(ProjectError):
        verified_checks(engine, project, ws)


def test_unique_binding_and_classification(review_db):
    from app.schemas.case import ReviewCommand, CaseDraft
    repo, pid = review_db
    cid = candidate(repo, pid)
    repo.review(pid, cid, ReviewCommand(version=1, action="approve"))
    check = dict(node="tests/test_search.py::test_match", project_id=pid, revision=1)
    with repo.connection() as db:
        first = db.execute("SELECT * FROM formal_cases").fetchone()
    record = check | {"case_id": first["id"]}
    repo.bind(pid, cid, 1, record)
    with pytest.raises(ProjectError):
        repo.bind(pid, cid, 1, record)
    other = candidate(repo, pid, title="其他搜索")
    repo.review(pid, other, ReviewCommand(version=1, action="approve"))
    with repo.connection() as db:
        second = db.execute("SELECT id FROM formal_cases WHERE candidate_id=?", (other,)).fetchone()[0]
        draft = json.loads(first["content"])
    with pytest.raises(ProjectError):
        repo.bind(pid, other, 1, check | {"case_id": second})
    repo.review(pid, cid, ReviewCommand(action="edit", version=2, draft=CaseDraft(**(draft | {"module": "新模块"}))))
    repo.review(pid, cid, ReviewCommand(action="approve", version=3))
    with repo.connection() as db:
        assert db.execute("SELECT revision FROM formal_cases WHERE id=?", (first["id"],)).fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM case_bindings").fetchone()[0] == 1
