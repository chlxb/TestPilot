import json
import os
import sqlite3
from uuid import uuid4

import pytest

from app.core.errors import ProjectError
from app.repositories import database
from app.schemas.task import TaskCreate
from tests.test_tasks import records, make_task


def test_upgrade(records, monkeypatch):
    repo, project, config = records
    task, _ = repo.submit(project["id"], make_task(config))
    with repo.connection() as db, db:
        for table in ("goal_scenarios", "goal_events", "goal_sessions"):
            db.execute(f"DROP TABLE {table}")
        db.execute("UPDATE test_tasks SET mode='regression',page_limit=NULL")
        db.execute("INSERT INTO regression_items VALUES(?,0,'sample','{}')", (task["id"],))
        db.execute("PRAGMA user_version=8")
    with monkeypatch.context() as patch:
        def fail(db):
            db.execute("DROP INDEX task_queue")
            raise sqlite3.DatabaseError("模拟升级失败")
        patch.setattr(database, "migrate_goals", fail)
        with pytest.raises(sqlite3.DatabaseError), repo.connection():
            pass
    with sqlite3.connect(repo.database_path) as db:
        assert db.execute("pragma user_version").fetchone()[0] == 8
        assert db.execute("SELECT 1 FROM sqlite_master WHERE name='task_queue'").fetchone()
    with repo.connection() as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT task_id FROM regression_items").fetchone()[0] == task["id"]
        assert db.execute("PRAGMA user_version").fetchone()[0] == 9

def task(config, **goal):
    return TaskCreate(request_id=str(uuid4()), name="目标", mode="goal_explore",
                      configuration_id=config["id"], goal={"url":config["url"], "objective":"登录", **goal})


def test_modes(records):
    _, _, config = records
    base = make_task(config).model_dump(include={"request_id","name","configuration_id"})
    assert TaskCreate(**base).page_limit == 1
    assert task(config).page_limit is None
    for fields in ({"page_limit":30}, {"page_limit":1}):
        assert TaskCreate(**base, **fields).page_limit == fields["page_limit"]
    for bad in ({"page_limit":0}, {"page_limit":31}, {"goal":{}},
                {"mode":"goal_explore","goal":{"url":config["url"],"objective":"   "}},
                {"mode":"goal_explore","goal":task(config).goal,"page_limit":1},
                {"mode":"goal_explore","goal":task(config).goal,"case_ids":[]}):
        with pytest.raises(ValueError):
            TaskCreate(**base, **bad)

def test_scope(records):
    repo, project, config = records
    pid = project["id"]
    for update in ({"minutes":0},{"minutes":61},{"operations":301},{"operations":False},
                   {"url":"javascript:void(0)"},{"url":"https://user@demo.test"},
                   {"url":config["url"]+"#/home?token=a"},{"url":"https://elsewhere.test"},
                   {"objective":"密码：1234"}):
        with pytest.raises((ValueError, ProjectError)):
            repo.submit(pid, task(config, **update))
    assert not repo.list(pid)
    saved, _ = repo.submit(pid, task(config, url=config["url"].rstrip("/")+"/#/login", objective="  检查登录  "))
    assert saved["url"].endswith("#/login") and saved["state"] == "queued"
    assert repo.details(saved)["goal"]["objective"] == "  检查登录  "
    assert repo.claim()["id"] == saved["id"]


@pytest.mark.parametrize("state", ["awaiting_claim", "queued"])
def test_legacy_confirmation(records, state):
    repo, pid, tid, version = create_goal(records)
    with repo.connection() as db, db:
        db.execute("UPDATE test_tasks SET state=? WHERE id=?", (state, tid))
        db.execute("UPDATE goal_sessions SET snapshot=json_remove(snapshot,'$.execution_protocol') WHERE task_id=?", (tid,))
    assert repo.claim() is None
    assert repo.get(pid,tid)["state"] == "awaiting_claim"
    preview = repo.preview(pid,tid)
    new, _ = repo.rerun(pid,tid,str(uuid4()),preview["confirmation"])
    assert repo.get(pid,tid)["state"] == "cancelled"
    assert repo.claim()["id"] == new["id"]

def test_frozen_version(records):
    repo, p, config = records
    pid = p["id"]
    rid = str(uuid4())
    ref = {"rid":rid,"version":1,"criterion":"login"}
    doc = {"criteria":[{"id":"login","condition":"刷新","expected":"保持登录"}]}
    with repo.connection() as db, db:
        db.execute("UPDATE test_configurations SET auth_mode='storage_state'")
        db.execute("INSERT INTO requirements VALUES(?,?,1,1,'approved',1,NULL,'t')", (pid,rid))
        db.execute("INSERT INTO requirement_versions VALUES(?,?,1,?,'t')", (pid,rid,json.dumps(doc)))
    data = task(config, standards=[ref], anonymous=True)
    saved, created = repo.submit(pid, data)
    assert created and saved["auth_mode"] == "anonymous"
    with repo.connection() as db, db:
        db.execute("UPDATE requirements SET current_version=2")
        db.execute("UPDATE test_configurations SET url='https://another.test'")
    assert not repo.submit(pid, data)[1]
    snapshot = repo.details(saved)["goal"]
    assert snapshot["original_auth"] == "storage_state" and snapshot["standards"][0]["expected"] == "保持登录"
    with pytest.raises(ProjectError):
        repo.submit(pid, data.model_copy(update={"name":"changed"}))
    with pytest.raises(ProjectError):
        repo.submit(pid, task(config,url="https://another.test", standards=[ref]))
    with pytest.raises(ProjectError):
        repo.submit(str(uuid4()), data)

def test_readme(records):
    from pathlib import Path
    repo, p, config = records
    repo.submit(p["id"], make_task(config))
    example = (Path(__file__).parents[1]/"README.md").read_text().split("## 按目标探索")[1].split("```python")[1].split("```")[0]
    exec(example, dict(repo=repo, pid=p["id"], config=config))
    assert len(repo.list(p["id"])) == 2

from concurrent.futures import ThreadPoolExecutor
from app.repositories import goal


def create_goal(records, **options):
    repo, project, config = records
    pid = project["id"]
    row, _ = repo.submit(pid, task(config, **options))
    return repo, pid, row["id"], repo.details(row)["goal"]["version"]


def test_private_owner(records):
    args = create_goal(records)
    repo,pid,tid,v = args
    assert repo.claim()["id"] == tid
    for params in ((repo,"no",tid,v),(repo,pid,tid,"bad")):
        with pytest.raises(ProjectError):
            goal.bind(*params,"a"*64)
    def take(key):
        try:
            goal.bind(*args,key)
            return True
        except ProjectError:
            return False
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(take,["a"*64,"b"*64])) == 1
    assert not take("a"*64)


def running(records):
    args = create_goal(records)
    repo, pid, tid, version = args
    repo.claim()
    goal.bind(*args,"a"*64)
    with repo.connection() as db, db:
        db.execute("UPDATE goal_sessions SET observation='{}' WHERE task_id=?",(tid,))
    return (*args,"a"*64)


def test_events(records,caplog):
    args = running(records)
    action = {"op":"observe"}
    assert goal.event(*args,1,action)==goal.event(*args,1,action)
    assert goal.progress(*args)["next_seq"] == 2
    for seq,data in [(1,{"op":"back"}),(3,action),(2,{"op":"fill","value":"password=secret123"})]:
        with pytest.raises(ProjectError):
            goal.event(*args,seq,data)
    with pytest.raises(ProjectError):
        goal.progress(*args[:-1],"b"*64)
    assert "secret123" not in caplog.text

def test_dispatch(records):
    repo,pid,tid,v = args = create_goal(records)
    other, _ = repo.submit(pid, make_task(records[2]))
    auth = (*args, "a"*64)
    first = repo.claim()
    assert first["id"] == tid
    assert repo.claim() is None
    goal.bind(*auth)
    active = dict(first,goal={"version":v},session_key=auth[-1])
    assert active["id"] == tid
    assert not goal.dispatch(repo,active,None)
    goal.dispatch(repo,active,{"seq":0,"observation":{"path":"/"}})
    for seq in (1,2):
        action = {"op":"observe"}
        goal.event(*auth,seq,action)
        assert goal.dispatch(repo,active,None)["seq"] == seq
        assert not goal.dispatch(repo,active,None)
        goal.dispatch(repo,active,{"seq":seq,"observation":{"path":"/"}})
        assert goal.event(*auth,seq,action)["response"]["seq"]==seq

def test_cancel_waiting_and_expiry(records):
    repo,pid,tid,v = args = create_goal(records)
    assert repo.cancel(pid,tid)["state"]=="cancelled"
    with pytest.raises(ProjectError):
        goal.bind(*args,"a"*64)
    args = create_goal(records)
    with repo.connection() as db, db:
        db.execute("UPDATE goal_sessions SET heartbeat=0 WHERE task_id=?",(args[2],))
    assert repo.claim()["id"] == args[2]


def test_cancel_running(records):
    repo,pid,tid,v,key = args = running(records)
    row = repo.get(pid,tid)
    assert repo.cancel(pid,tid)["state"] == "cancelling"
    with pytest.raises(ProjectError):
        goal.event(*args,1,{"op":"finish"})
    assert repo.finish(row,"completed","no_findings")["state"]=="cancelled"
    assert repo.finish(row,"interrupted")["state"]=="cancelled"

def test_goal_rerun(records):
    repo,pid,tid,v = create_goal(records)
    repo.cancel(pid,tid)
    proof = repo.preview(pid,tid)["confirmation"]
    with repo.connection() as db, db:
        db.execute("UPDATE test_configurations SET url='https://new.test'")
    with pytest.raises(ProjectError):
        repo.rerun(pid,tid,str(uuid4()),proof)
    preview = repo.preview(pid,tid)
    req = str(uuid4())
    new, created = repo.rerun(pid,tid,req,preview["confirmation"])
    assert created and new["url"]=="https://new.test" and new["state"]=="queued"
    assert new["rerun_of"]==tid and repo.details(new)["goal"]["version"]!=v
    assert not repo.rerun(pid,tid,req,preview["confirmation"])[1]
    assert repo.get(pid,tid)["state"]=="cancelled"

def test_business(records):
    args = running(records)
    repo,pid,tid,*_ = args
    with repo.connection() as db, db:
        db.execute("UPDATE goal_sessions SET observation=NULL WHERE task_id=?",(tid,))
    row = repo.get(pid,tid)
    row = dict(row,goal={"version":args[3]},session_key=args[4])
    goal.dispatch(repo,row,{"seq":0,"observation":{"path":"/"}})
    def commit(seq,command):
        goal.event(*args,seq,command)
        request = goal.dispatch(repo,row,None)
        assert request["seq"]==seq
        goal.dispatch(repo,row,{"seq":seq,"observation":{"path":"/home","text":"进入工作台"}})
    plan = dict(title="登录刷新",id="refresh",target=0,precondition="有登录态",steps="刷新",
                source="user",expected="登录")
    commit(1,{"op":"plan","scenario":plan})
    commit(2,{"op":"reload"})
    item = dict(plan,evidence=[2],observed="进入工作台",reason="保持登录",outcome="matched")
    for bad in ({"evidence":[99]},{"observed":"编造"},{"source":"conflict"},{"id":"other"}):
        with pytest.raises(ProjectError):
            goal.event(*args,3,{"op":"judge","scenario":item|bad})
    commit(3,{"op":"judge","scenario":item})
    with pytest.raises(ProjectError):
        goal.event(*args,4,{"op":"judge","scenario":item})
    assert goal.progress(*args)["scenarios"] == [item]

@pytest.fixture
def isolated(records, tmp_path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from pathlib import Path
    from app.adapters.engine.workspace import EngineAdapter
    from app.services.task_worker import TaskWorker
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type","text/html;charset=utf-8")
            self.end_headers()
            if self.path == "/orders":
                self.wfile.write('<h1>订单管理</h1><a href="/orders/T001">查看订单 T001</a>'.encode())
                return
            if self.path == "/orders/T001":
                self.wfile.write('<h1>订单详情 T001</h1><p>订单状态：待处理</p>'.encode())
                return
            if self.path == "/login":
                if "verified=1" in self.headers.get("Cookie",""):
                    self.wfile.write('<h1>已登录工作台</h1>'.encode())
                else:
                    self.wfile.write(b"""<form method="post" action="/login" onsubmit="if(!this.username.value || !this.password.value){document.querySelector('output').innerText='Required';return false}"><input name="username"><input type="password" name="password"><button type="submit">Login</button><output></output></form>""")
                return
            self.wfile.write("""<html><body><h1>工作台</h1><a href="/orders">待办 T001 待处理</a><button onclick="document.querySelector('dialog').showModal()">查看</button>
            <dialog>业务提示</dialog><input placeholder="必填项" required><button onclick="document.getElementById('tip').innerText='需要填写'">校验</button>
            <div id="tip"></div><a href="/detail">详情</a></body></html>""".encode())
        def do_POST(self):
            if self.path != "/login":
                return self.send_error(404)
            self.send_response(303)
            self.send_header("Set-Cookie","verified=1; HttpOnly; SameSite=Strict")
            self.send_header("Location","/login")
            self.end_headers()

        def log_message(self,*args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1",0), Page)
    Thread(target=server.serve_forever,daemon=True).start()
    repo, project, config = records
    pid = project["id"]
    adapter = EngineAdapter(Path(__file__).resolve().parents[2]/"proj")
    if not adapter.python.exists():
        pytest.skip("需要独立引擎")
    ws = adapter._workspace(adapter._call(["workspace","init","--workspace",str(tmp_path/"临时空间"),"--json"]))
    adapter.init_project(ws, project["code"],pid)
    monkeypatch.setattr(adapter,"checked_workspace",lambda:ws)
    worker = TaskWorker(repo,adapter,75)
    monkeypatch.setattr(worker.adapter,"prepare", lambda *_:ws)
    url = f"http://127.0.0.1:{server.server_port}/"
    with repo.connection() as db, db:
        db.execute("UPDATE test_configurations SET browser_channel='chrome', url=?", (url,))
    try:
        yield repo,pid,dict(config,url=url),worker,adapter,ws
    finally:
        worker.stop()
        server.shutdown()
        server.server_close()


def wait_until(fn, timeout=25):
    import time
    end = time.monotonic()+timeout
    while time.monotonic()<end:
        result = fn()
        if result:
            return result
        time.sleep(.14)
    pytest.fail("等待超时")


def interact(isolated, headed=False, label="校验", **options):
    repo,pid,config,worker,engine,ws = isolated
    expected = "需要填写" if label=="校验" else "业务提示"
    data = task(config,objective="检查"+label, expected=expected, **options)
    row, _ = repo.submit(pid,data.model_copy(update={"headed":headed}))
    tid = row["id"]
    import unittest.mock as mock

    class TestExplorer:
        active = None
        def __init__(self, root):
            self.commands = iter([{"op":"plan","scenario":plan}, {"op":"click","ref":None},
                                  {"op":"judge","scenario":item}, {"op":"finish"}])

        def check_login(self):
            pass

        def start(self, task, context, record):
            self.active = True
            self.controls = context["page"]["observation"].get("controls", [])

        def poll(self):
            self.active = None
            command = next(self.commands)
            if "ref" in command:
                command["ref"] = next(c["ref"] for c in self.controls if c["label"]==label)
            return [command]

        def close(self):
            pass

    plan = dict(title="检查"+label,id="validation",target=0,precondition="本机模拟页面",
                steps="点击"+label,source="user",expected=expected)
    item = dict(plan,evidence=[2],observed=expected,reason="显示预期文字",outcome="matched")
    with mock.patch.object(worker, "provider_factory", TestExplorer):
        worker.start()
        wait_until(lambda:repo.get(pid,tid)["state"] in ("completed","failed","interrupted"))
    final = repo.get(pid,tid)
    assert final["state"]=="completed", dict(final)
    return final


def test_session(isolated):
    final = interact(isolated)
    assert final["report_path"]

from app.services.report import ReportService


def test_proof(isolated):
    repo,pid,config,worker,engine,ws = isolated
    task = interact(isolated)
    reports = ReportService(repo,engine)
    key = task["id"]
    doc = reports.detail(pid,key)
    assert doc["goal"]["all_matched"],doc["goal"]
    assert doc["goal"]["steps"][2]["seq"]==2
    with pytest.raises(ProjectError):
        reports.detail(str(uuid4()),key)
    folder = reports.directory(task)
    step = folder/"step-2.json"
    step.write_text("<script>bad()</script>")
    changed = reports.detail(pid,key)
    assert not changed["goal"]["all_matched"] and changed["file_status"]=="partial"
    assert "bad()" not in json.dumps(changed,default=str)
    step.unlink()
    step.symlink_to(folder.parent/"outside")
    assert not reports.detail(pid,key)["goal"]["verified"]
    with pytest.raises(ProjectError):
        reports.artifact(pid,key,"../goal.json")

def test_history(isolated):
    from app.services.case import CaseService
    from app.repositories.project import ProjectRepository
    repo,pid,cfg,worker,engine,ws = isolated
    cases = CaseService(ProjectRepository(repo.database_path),repo,engine)
    first = interact(isolated)
    item = cases.sync(pid)["items"][0]
    assert item["observations"]==1 and item["state"]=="pending"
    assert cases.sync(pid)["items"][0]["observations"]==1
    second = interact(isolated)
    items = cases.sync(pid)["items"]
    assert len(items)==1 and items[0]["observations"]==2
    assert {s["task_id"] for s in items[0]["sources"]}=={first["id"],second["id"]}
    assert items[0]["state"]=="pending" and items[0]["sources"][0]["original"]["scenario_key"]=="goal.validation"

@pytest.mark.parametrize(("source","outcome","reason"),[
    ("conflict","pending","需求和本次说明有冲突"),
    ("unknown","blocked","缺少指定测试数据"),
    ("suggested","uncovered","页面要求创建项目，超出只读范围"),
    ("unknown","pending","文案标准缺失")])
def test_skill_boundaries(records,source,outcome,reason):
    args = running(records)
    repo,pid,tid,*_=args
    plan = dict(id="login",target=0,title="登录",precondition="打开入口",steps="核对提示",source=source)
    row=dict(repo.get(pid,tid),goal={"version":args[3]},session_key=args[4])
    goal.event(*args,1,{"op":"plan","scenario":plan})
    goal.dispatch(repo,row,None)
    goal.dispatch(repo,row,{"seq":1,"observation":{"accepted":True}})
    goal.event(*args,2,{"op":"observe"})
    goal.dispatch(repo,row,None)
    goal.dispatch(repo,row,{"seq":2,"observation":{"text":"请登录","path":"/login"}})
    item = dict(plan,evidence=[2],observed="请登录",reason=reason,outcome=outcome)
    with pytest.raises(ProjectError):
        goal.event(*args,3,{"op":"judge","scenario":item|{"outcome":"matched"}})
    goal.event(*args,3,{"op":"judge","scenario":item})
    assert goal.progress(*args)["scenarios"][0]["reason"]==reason

def test_stopped_and_restarted(isolated, request):
    repo,pid,cfg,worker,_,_ = isolated
    from unittest.mock import patch
    stub = patch.object(worker, "provider_factory")
    fake = stub.start().return_value
    request.addfinalizer(stub.stop)
    fake.active = True
    fake.poll.return_value = None
    def launch():
        args = create_goal((repo,{"id":pid},cfg))
        worker.start()
        def first_evidence():
            row = repo.get(pid,args[2])
            if row["state"] in ("failed","interrupted"):
                pytest.fail(f"启动中断 {row['diagnostic_code']} {row['diagnostic_message']}")
            return repo.details(row)["goal"]["live"]
        wait_until(first_evidence)
        return args
    args=launch()
    tid=args[2]
    worker.stop()
    row=repo.get(pid,tid)
    assert row["state"]=="interrupted" and row["report_completeness"]=="partial",dict(row)
    with pytest.raises(ProjectError):
        goal.event(*args,"a"*64,1,{"op":"observe"})
    again,_=repo.rerun(pid,tid,str(uuid4()),repo.preview(pid,tid)["confirmation"])
    assert again["state"]=="queued" and again["rerun_of"]==tid
    repo.cancel(pid,again["id"])
    live=launch()
    repo.cancel(pid,live[2])
    wait_until(lambda:repo.get(pid,live[2])["state"]=="cancelled")
    queued,_=repo.submit(pid,make_task(cfg))
    wait_until(lambda:repo.get(pid,queued["id"])["state"] in ("completed","failed"))
    assert repo.get(pid,queued["id"])["state"]=="completed"
    assert repo.get(pid,tid)["state"]=="interrupted"

def test_numeric_alias_in_uuid(records):
    repo,project,config=records
    cid="aa11bb00-0000-4000-8000-138000000001"
    with repo.connection() as db,db:
        db.execute("UPDATE test_configurations SET id=? WHERE id=?",(cid,config["id"]))
    data=task(dict(config,id=cid))
    row,_=repo.submit(project["id"],data)
    assert row["configuration_id"]==cid
    with pytest.raises(ProjectError):
        repo.submit(project["id"],data.model_copy(update={"name":"手机号 13800000000","request_id":str(uuid4())}))


def test_codex_unavailable(records, monkeypatch):
    from app.services.task_worker import TaskWorker
    from types import SimpleNamespace
    from pathlib import Path
    repo,pid,tid,v = create_goal(records)
    monkeypatch.setattr("app.adapters.engine.codex.shutil.which", lambda _: None)
    worker = TaskWorker(repo,SimpleNamespace(root=Path(".")),60)
    worker.execute(repo.claim())
    assert repo.get(pid,tid)["diagnostic_code"] == "codex_missing"
    next_task, _ = repo.submit(pid,make_task(records[2]))
    assert repo.claim()["id"] == next_task["id"]


def test_invalid_skill(tmp_path,monkeypatch):
    monkeypatch.setattr("app.adapters.engine.codex.shutil.which", lambda _: "codex")
    from app.adapters.engine.codex import Explorer
    with pytest.raises(ProjectError) as err:
        Explorer(tmp_path)
    assert err.value.detail["code"] == "skill_missing"


def test_disconnected_and_stale(records):
    args = running(records)
    repo,pid,tid,version,key = args
    row = dict(repo.get(pid,tid),goal={"version":version},session_key=key)
    goal.event(*args,1,{"op":"observe"})
    with pytest.raises(ProjectError):
        goal.dispatch(repo,row,{"seq":2})
    with pytest.raises(ProjectError):
        goal.dispatch(repo,dict(row,session_key="bad"),None)
    assert goal.dispatch(repo,row,None)["seq"] == 1
    goal.dispatch(repo,row,{"seq":1,"observation":{"path":"/"}})
    with pytest.raises(ProjectError):
        goal.dispatch(repo,row,{"seq":1,"observation":{"path":"/other"}})
    repo.cancel(pid,tid)
    with pytest.raises(ProjectError):
        goal.progress(*args)

@pytest.mark.skipif(os.getenv("TP_REAL_SKILL") != "1", reason="需本机 Codex 登录与临时浏览器")
@pytest.mark.parametrize("headed,objective", [
    (True, "点击校验，验证空输入出现需要填写提示"),
    (False, "点击查看，验证弹窗显示业务提示"),
])
def test_real_local_skill(isolated, headed, objective):
    repo,pid,cfg,worker,engine,ws = isolated
    data = task(cfg,objective=objective).model_copy(update={"headed":headed})
    row, _ = repo.submit(pid,data)
    worker.start()
    tid = row["id"]
    wait_until(lambda:repo.get(pid,tid)["state"] in ("completed","failed","interrupted"),1800)
    final = repo.get(pid,tid)
    detail = repo.details(final)["goal"]
    assert final["state"]=="completed", (final["diagnostic_code"], final["diagnostic_message"], detail["progress"])
    report = ReportService(repo,engine).detail(pid,tid)["goal"]
    assert report["verified"] and report["all_matched"], report["scenarios"]

@pytest.mark.parametrize(("code","stderr","output","expected"),[
    (1,b"401 Unauthorized",b"", "codex_auth"),
    (1,b"network",b"", "codex_failed"),
    (1,b"page: 401 Unauthorized\nERROR: 429 Too Many Requests",b"", "codex_rate"),
    (1,b"login form test: failed to connect",b"", "codex_network"),
    (0,b"",b'{"receipt":"other","command":{"op":"finish"}}', "skill_protocol")
])
def test_turn_rejects_errors(code,stderr,output,expected):
    from app.adapters.engine.codex import Explorer
    from unittest.mock import Mock
    agent = Explorer.__new__(Explorer)
    agent.active = Mock()
    agent.active.poll.return_value = code
    agent.reader = Mock()
    agent.reader.is_alive.return_value = False
    agent.receipt = "task:skill:1"
    agent.output = output, stderr
    agent.close = Mock()
    with pytest.raises(ProjectError) as caught:
        agent.poll()
    assert caught.value.detail["code"] == expected


def test_old_agent_api_closed():
    from app.api.tasks import task_router
    assert all("/goal" not in route.path for route in task_router(None, None).routes)


def test_unowned_dispatch(records):
    args=running(records)
    repo,pid,tid,version,key=args
    active=dict(repo.get(pid,tid),goal={"version":version},session_key=key)
    with pytest.raises(ProjectError):
        goal.dispatch(repo,dict(active,goal={"version":"stale"}),None)
    with pytest.raises(ProjectError):
        goal.event(*args,1,{"op":"fill","ref":"1.2","value":"token=abcdef"})
    assert "owner" not in repo.details(repo.get(pid,tid))["goal"]

@pytest.mark.skipif(os.getenv("TP_REAL_SKILL") != "1", reason="需本机 Codex 登录与测试站")
@pytest.mark.parametrize(("objective","path"),[
    ("工作台点击待办 T001，若进入其他一级菜单就结束该分支并返回，继续点击查看，验证弹窗显示业务提示。", "return"),
    ("从工作台待办 T001 跟进到订单管理，打开对应订单详情，核对状态为待处理。", "detail"),
    ("检查工作台待办是否正常。", "agent"),
])
def test_real_branches(isolated, objective, path):
    repo,pid,cfg,worker,engine,ws = isolated
    row, _ = repo.submit(pid,task(cfg,objective=objective))
    worker.start()
    tid = row["id"]
    wait_until(lambda:repo.get(pid,tid)["state"] in ("completed","failed","interrupted"),1800)
    final = repo.get(pid,tid)
    assert final["state"]=="completed", (final["diagnostic_code"], final["diagnostic_message"])
    report = ReportService(repo,engine).detail(pid,tid)["goal"]
    assert report["verified"] and any(s.get("reason") for s in report["scenarios"])
    steps = [s["observation"] for s in report["steps"] if "path" in s["observation"]]
    paths = [s["path"] for s in steps]
    print(path, paths, [s["outcome"] for s in report["scenarios"]],flush=True)
    if path=="return":
        assert "/orders" in paths and "/orders/T001" not in paths
        assert any(s["path"]=="/" and "业务提示" in s["text"] for s in steps[paths.index("/orders")+1:])
    if path=="detail":
        assert "/orders/T001" in paths and any("待处理" in s["text"] for s in steps if s["path"]=="/orders/T001")

@pytest.mark.skipif(os.getenv("TP_REAL_SKILL") != "1", reason="本机 Codex 和隔离登录表单")
@pytest.mark.parametrize("case", ["required","refresh","missing"])
def test_real_login(isolated,case):
    repo,pid,cfg,worker,engine,ws = isolated
    objective = ("点击 Login 验证空表单出现 Required" if case=="required"
                 else "用已授权的专用测试身份登录，刷新后应显示已登录工作台。账号不可用时记录受阻，禁止猜测账号。")
    if case == "refresh":
        from pathlib import Path
        import secrets
        folder = Path(ws.paths["local"])/repo_project(repo,pid)/cfg["id"]
        folder.mkdir(parents=True,exist_ok=True)
        secret = secrets.token_hex(12)
        (folder/"demo.credentials.json").write_text(json.dumps(dict(username="dummy",password=secret)))
    data = task(cfg,url=cfg["url"]+"login",objective=objective,identity="demo",auth_actions=["Login"])
    row,_ = repo.submit(pid,data)
    worker.start()
    tid = row["id"]
    wait_until(lambda:repo.get(pid,tid)["state"] in ("completed","failed","interrupted"),1800)
    final = repo.get(pid,tid)
    assert final["state"]=="completed", (final["diagnostic_code"], final["diagnostic_message"])
    report = ReportService(repo,engine).detail(pid,tid)["goal"]
    actions = [s["action"]["op"] for s in report["steps"]]
    print(case, actions, report["counts"],flush=True)
    assert report["verified"]
    if case=="missing":
        assert report["counts"]["blocked"] and not report["all_matched"]
    elif case=="refresh":
        assert "reload" in actions and "credential" in actions and report["all_matched"]
        assert secret not in json.dumps(report,ensure_ascii=False)
        assert "dummy" not in json.dumps(report,ensure_ascii=False)
    else:
        assert "click" in actions and report["all_matched"]


def repo_project(repo,pid):
    with repo.connection() as db:
        return db.execute("SELECT code FROM projects WHERE id=?",(pid,)).fetchone()[0]

@pytest.mark.skipif(os.getenv("TP_REAL_SKILL") != "1", reason="需本机 Codex、前端和隔离项目")
def test_real_web_launch(isolated):
    import httpx
    import os
    from pathlib import Path
    import socket
    import subprocess
    from threading import Thread
    import uvicorn
    from app.api.tasks import task_router
    from app.api.reports import report_router
    from fastapi import FastAPI
    from app.repositories.project import ProjectRepository

    def free_port():
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            return sock.getsockname()[1]

    repo,pid,cfg,worker,engine,ws = isolated
    root = Path(__file__).resolve().parents[2]
    api = FastAPI()
    api.include_router(task_router(repo,worker),prefix="/api")
    api.include_router(report_router(ReportService(repo,engine)),prefix="/api")

    @api.get("/api/projects")
    def projects():
        return [dict(x) for x in ProjectRepository(repo.database_path).list()]

    @api.get("/api/projects/{project}/test-configurations")
    def configs(project:str):
        assert project == pid
        with repo.connection() as db:
            return [dict(x) for x in db.execute("SELECT * FROM test_configurations WHERE project_id=?",(pid,))]

    @api.get("/api/projects/{project}/test-configurations/{cid}")
    def detail(project:str,cid:str):
        return next(x for x in configs(project) if x["id"]==cid)

    @api.get("/api/health")
    def health():
        return {"status":"ok"}

    port,proxy = free_port(),free_port()
    direct = f"http://127.0.0.1:{port}"
    ui = f"http://127.0.0.1:{proxy}"
    server = uvicorn.Server(uvicorn.Config(api,host="127.0.0.1",port=port,log_level="error"))
    thread = Thread(target=server.run,daemon=True)
    thread.start()
    env = dict(os.environ, VITE_DEV_PORT=str(proxy), VITE_PROXY_TARGET=direct,VITE_API_BASE_URL="/api")
    vite = subprocess.Popen(["node","node_modules/vite/bin/vite.js"],cwd=root/"frontend",env=env,
                             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        def ready():
            try:
                return httpx.get(ui+"/api/health",timeout=1).status_code==200
            except httpx.HTTPError:
                return False
        wait_until(ready)
        assert httpx.get(direct+"/api/health").json()==httpx.get(ui+"/api/health").json()
        script = r"""
from playwright.sync_api import sync_playwright
import sys
ui,pid,cid,visible=sys.argv[1:]
with sync_playwright() as driver:
    browser = driver.chromium.launch(channel="chrome")
    page=browser.new_page()
    page.goto(ui+"/#/execution/explore")
    page.evaluate("([p,c])=>{localStorage.setItem('testpilot.currentProjectId',p);localStorage.setItem('testpilot.configuration.'+p,c)}",[pid,cid])
    page.reload()
    page.locator("textarea").first.fill("点击校验，核对空值出现需要填写")
    page.locator("select").filter(has_text="打开桌面浏览器").select_option(index=int(visible))
    with page.expect_response(lambda r:r.url.endswith("/test-tasks") and r.request.method=="POST") as response:
        page.get_by_role("button",name="启动探索",exact=True).click()
    row=response.value.json()
    assert response.value.status==201 and row["headed"]==bool(int(visible)),row.get("detail")
    print(row["id"])
    browser.close()
"""
        for headed in (True,False):
            tid = subprocess.check_output([str(engine.python), "-c", script,ui,pid,cfg["id"],str(int(headed))],
                                          text=True,timeout=55).strip()
            wait_until(lambda:repo.get(pid,tid)["state"] in ("completed","failed","interrupted"),1800)
            result=repo.get(pid,tid)
            assert result["state"]=="completed",(result["diagnostic_code"],result["diagnostic_message"])
            path=f"/api/projects/{pid}/test-reports/{tid}"
            actual=httpx.get(direct+path).raise_for_status().json()
            assert actual==httpx.get(ui+path).raise_for_status().json()
            assert actual["goal"]["verified"]
            print(headed,tid,result["report_path"],flush=True)
    finally:
        server.should_exit=True
        thread.join(5)
        vite.terminate()
        vite.wait(timeout=10)

def test_long_session_and_recovery(isolated, monkeypatch):
    repo,pid,cfg,worker,engine,ws = isolated
    plan=dict(id="stability",target=0,title="多次刷新",precondition="测试入口",steps="反复刷新后核对标题",
              source="user",expected="工作台")
    assessment=dict(plan,outcome="matched",observed="工作台",reason="各次刷新后工作台标题可见",evidence=list(range(2,34)))
    decisions = iter([{"op":"plan","scenario":plan}]+[{"op":"reload"} for _ in range(32)]+[
        {"op":"judge","scenario":assessment},{"op":"finish"}])

    class Decisions:
        active = None

        def __init__(self,root):
            pass

        def check_login(self):
            pass

        def start(self,task,context,record):
            self.active=True

        def poll(self):
            self.active=None
            if not hasattr(self,"disconnected_once"):
                self.disconnected_once = True
                self.active = True
                from app.adapters.engine.decisions import Disconnected
                raise Disconnected(503,"fake_network","模拟未收到决策")
            event=next(decisions)
            if event["op"] in ("plan","judge"):
                return [event,next(decisions)]
            return [event]

        def close(self):
            self.active = None

    monkeypatch.setattr(worker, "provider_factory", Decisions)
    row,_=repo.submit(pid,task(cfg,objective="刷新后仍显示工作台"))
    worker.start()
    key=row["id"]
    wait_until(lambda:repo.get(pid,key)["state"] in ("completed","failed","interrupted"),80)
    final=repo.get(pid,key)
    assert final["state"]=="completed", (final["diagnostic_code"],final["diagnostic_message"],repo.details(final)["goal"]["progress"])
    info = ReportService(repo,engine).detail(pid,key)["goal"]
    assert info["verified"] and len(info["steps"])>30
    assert [step["action"]["op"] for step in info["steps"]].count("reload")==32
    assert info["all_matched"]


def test_recover_orphaned_turn(records,monkeypatch):
    import json
    from app.adapters.engine import process
    args = running(records)
    repo,pid,tid,*_ = args
    task=repo.get(pid,tid)
    seen=[]
    def recover(raw,uid):
        seen.append(uid)
        return False
    original=process.recover_stopped
    monkeypatch.setattr(process,"recover_stopped",recover)
    assert not original(json.dumps({"agent":{"pid":57},"pid":9}),tid)
    assert seen==[tid+"-agent"]
    assert repo.claim() is None
    repo.finish(task,"interrupted")
    with pytest.raises(ProjectError):
        goal.event(*args,1,{"op":"observe"})


def test_decision_timeout_distinct_from_completion():
    from app.adapters.engine.codex import Explorer
    from unittest.mock import Mock
    agent = Explorer.__new__(Explorer)
    agent.reader = Mock()
    agent.reader.is_alive.return_value = True
    agent.started = -1000
    with pytest.raises(ProjectError) as caught:
        agent.poll()
    assert caught.value.detail["code"] == "goal_lost"

def test_model_turn_has_no_test_secrets(monkeypatch):
    from app.adapters.engine.codex import Explorer
    monkeypatch.setenv("PAYMENT_TEST_PASSWORD","not-sent")
    monkeypatch.setenv("DATABASE_PATH","/private/db")
    assert "PAYMENT_TEST_PASSWORD" not in Explorer.environment()
    assert "DATABASE_PATH" not in Explorer.environment()
    assert "PATH" in Explorer.environment()


def test_legacy_commands_get_no_api(records):
    from app.api.tasks import task_router
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    repo,pid,tid,v = create_goal(records)
    api=FastAPI()
    api.include_router(task_router(repo,None))
    client=TestClient(api)
    base=f"/projects/{pid}/test-tasks/{tid}/goal"
    assert client.get(base,params={"version":v}).status_code==404
    for path in ("claim","heartbeat","events","finish"):
        assert client.post(base+"/"+path,params={"version":v}).status_code==404
    assert repo.get(pid,tid)["state"] == "queued"

@pytest.mark.skipif(os.getenv("TP_REAL_SKILL") != "1", reason="需本机 Codex 与临时浏览器")
def test_real_combined_scope(isolated):
    repo,pid,cfg,worker,engine,ws = isolated
    objective = ("登录后应进入工作台。缺少指定测试账号时禁止登录、禁止新建用户。\n"
                 "仍需在本页点击 Login 做空值校验，应显示 Required。只许客户端验证。\n"
                 "依据页面观察推断必填提示是否友好，尚无明确的友好性标准。\n"
                 "评估提示语言。标准 A 规定仅英文，标准 B 规定仅中文，两者同等有效。")
    data = task(cfg, url=cfg["url"]+"login",objective=objective,auth_actions=["Login"],identity="absent")
    row,_ = repo.submit(pid,data)
    worker.start()
    key = row["id"]
    wait_until(lambda:repo.get(pid,key)["state"] in ("completed","failed","interrupted"),1800)
    final=repo.get(pid,key)
    assert final["state"]=="completed", (final["diagnostic_code"],final["diagnostic_message"])
    report = ReportService(repo,engine).detail(pid,key)["goal"]
    print("mixed", report["counts"], [s.get("source") for s in report["scenarios"]],flush=True)
    assert report["verified"] and report["counts"]["blocked"] and report["counts"]["matched"]
    assert report["counts"]["pending"] >= 2
    assert any(s["source"]=="conflict" and s["outcome"]=="pending" for s in report["scenarios"])
    assert any(s["source"] in ("suggested","unknown") and s["outcome"]=="pending" for s in report["scenarios"])
    assert all(s.get("reason") for s in report["scenarios"])
    assert not any(s["action"]["op"] in ("credential","fill") for s in report["steps"])

def test_missing_login_does_not_authorize_browser(isolated,monkeypatch):
    from app.adapters.engine.codex import Explorer
    from unittest.mock import Mock, patch
    repo,pid,cfg,worker,engine,ws=isolated
    monkeypatch.setattr("app.adapters.engine.codex.shutil.which", lambda _: "codex")
    original=Explorer.check_login
    def check(agent):
        with patch("app.adapters.engine.codex.subprocess.run",return_value=Mock(returncode=1)):
            original(agent)
    monkeypatch.setattr(Explorer,"check_login",check)
    browser = Mock()
    monkeypatch.setattr(worker.adapter,"launch",browser)
    row,_ = repo.submit(pid,task(cfg))
    worker.execute(repo.claim())
    result = repo.get(pid,row["id"])
    assert result["diagnostic_code"]=="codex_auth" and result["state"]=="failed"
    assert not result["report_path"]
    browser.assert_not_called()
