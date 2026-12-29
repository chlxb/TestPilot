from io import StringIO
import json
from types import SimpleNamespace

import pytest
from testpilot.goal import read_start


def test_permit():
    args = SimpleNamespace(project="sample", project_id="a", execution_id="b")
    config = SimpleNamespace(configuration_id="c", url="http://localhost")
    env = dict(version=3, task="b", project_id="a", project="sample", configuration_id="c",
               url=config.url, snapshot="a"*64, minutes=1, operations=2)
    def run(options, start="START b"):
        return read_start(StringIO(json.dumps(options)+"\n"+start+"\n"),args,config)
    assert run(env) == env
    for field in ["project_id","task","configuration_id","snapshot","url","version"]:
        with pytest.raises(ValueError):
            run(env | {field:"bad"})
    with pytest.raises(ValueError):
        run(env, "")

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright
from testpilot.goal import Session
import os


@pytest.fixture
def site():
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"""<button onclick="document.querySelector('dialog').showModal()">Open</button>
                <dialog><input placeholder="Search"><button onclick="this.parentElement.close()">Close</button></dialog>
                <a href="/details">Details</a><button onclick="fetch('/create',{method:'POST'})">Create</button>
                <input type="password"><a href="http://localhost:1/">Outside</a>""")
        def log_message(self,*args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1",0),Page)
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def session(site):
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("TP_VERIFY_CHANNEL","chromium"))
        context = browser.new_context(service_workers="block")
        yield Session(context, site, {})
        browser.close()


def action(state, label, op="click", **more):
    ref = next(c["ref"] for c in state["controls"] if c["label"] == label)
    return dict(op=op,ref=ref,**more)


def test_steps(session):
    state = session.act({"op":"open"})
    intent = action(state,"Open")
    state = session.act(intent)
    assert "Close" in state["dialogs"][0] and not state["identity_available"]
    with pytest.raises(ValueError):
        session.act(intent)
    state = session.act(action(state,"Search","fill",value="sample"))
    assert session.page.locator("input").first.input_value() == "sample"
    state = session.act(action(state,"Close"))
    assert not state["dialogs"]
    state = session.act(action(state,"Details"))
    assert state["path"] == session.act({"op":"reload"})["path"] == "/details"

def test_policy(session):
    state = session.act({"op":"open"})
    for name in ("Create","Outside"):
        with pytest.raises(ValueError):
            session.act(action(state,name))
    with pytest.raises(ValueError):
        session.act({"op":"evaluate"})
    session.page.evaluate("fetch('/write',{method:'POST'}).catch(()=>{})")
    session.page.wait_for_timeout(120)
    assert session.alerts
    session.options["grant"] = {"label":"保存","path":"/sample/newcase","object":"newcase"}
    assert session.authorized("保存","/sample/newcase")
    assert not session.authorized("保存","/sample/another")

from testpilot.goal import local_identity


def test_private(session, tmp_path):
    args = SimpleNamespace(project="sample")
    config = SimpleNamespace(configuration_id="local",auth=False)
    folder = tmp_path/"sample/local"
    folder.mkdir(parents=True)
    state = folder/"state.json"
    state.write_text("untouched")
    credentials = {"username":"sampleUser", "password":"myHiddenValue"}
    (folder/"qa.credentials.json").write_text(json.dumps(credentials))
    options = {"identity":"qa"}
    assert local_identity(SimpleNamespace(local=tmp_path),args,config,options) is None
    session.options = options
    session.secrets = list(credentials.values())
    state1 = session.act({"op":"open"})
    session.page.evaluate("document.body.append('sampleUser myHiddenValue')")
    event = action(state1,"password","credential",field="password")
    state2 = session.act(event)
    assert session.page.locator("[type=password]").input_value() == credentials["password"]
    for value in credentials.values():
        assert value not in json.dumps(state2)
    assert state.read_text() == "untouched"
    with pytest.raises(ValueError):
        session.act(action(state2,"password","fill",value="raw"))

from testpilot.goal import SessionProgress


def test_progress_without_business_limit():
    now = [0]
    progress = SessionProgress(lambda:now[0])
    ops = []
    fake = SimpleNamespace(page=SimpleNamespace(set_default_timeout=lambda n:None), act=lambda c:ops.append(c))
    progress.apply(0,{"op":"open"},fake)
    assert progress.apply(1,{"op":"observe"},fake)["used"] == 1
    last = progress.apply(2,{"op":"click"},fake)
    assert last["stop"] is None and last == progress.apply(2,{"op":"click"},fake)
    assert len(ops) == 3
    with pytest.raises(ValueError):
        progress.apply(2,{"op":"reload"},fake)
    now[0] = 4000
    for seq in range(3, 340):
        assert progress.apply(seq,{"op":"reload"},fake)["stop"] is None
    assert len(ops) == 340

from uuid import uuid4
from testpilot.execution import Execution
from testpilot.config import load_config
from testpilot.workspace import Workspace
from testpilot.goal import Evidence


def test_seal(tmp_path):
    config = load_config({"workspace": str(tmp_path/"测试 空间")},environ={})
    ws = Workspace.from_config(config)
    ws.init()
    from testpilot.reporting import create_report_dir
    from datetime import datetime
    stamp = datetime.now()
    opts = {"minutes":1,"operations":3,"snapshot":"a"*64}
    reports = []
    for reason in ("finished", "time"):
        tid = str(uuid4())
        run = ws.create_run_dir("sample","explore",tid)
        out = create_report_dir(ws.reports,"sample","explore","entry",stamp)
        reports.append(out)
        execution = Execution(tid,"sample",config,ws,run,out)
        evidence = Evidence(execution,opts)
        evidence.record(dict(seq=0,used=1,elapsed=1,observation={"path":"/"}),{"op":"open"})
        assert execution.data["phase"] == "running" and (out/"step-0.json").exists()
        evidence.seal([],reason,SessionProgress())
        assert execution.data["counts"]["uncovered"] == 1
        assert (out/"summary.md").is_file() and json.loads((out/"goal.json").read_text())["task"] == tid
    assert reports[0]!=reports[1]

def test_scenario_export(tmp_path):
    from testpilot.candidates import save_candidates, candidates
    tid = str(uuid4())
    pid = str(uuid4())
    sample = dict(title="弹窗",id="modal",steps="查看",observed="提示",expected="提示",evidence=[2])
    items = [dict(sample,outcome=k) for k in ("matched","mismatch","pending","blocked","uncovered")]
    save_candidates(tmp_path,pid,tid,[],scenarios=items,entry="/#/login")
    data = json.loads((tmp_path/"cases/explore"/(tid+".json")).read_text())
    assert [c["outcome"] for c in data["cases"]] == ["matched","mismatch"]
    save_candidates(tmp_path,pid,tid,[],scenarios=[])
    assert not json.loads((tmp_path/"cases/explore"/(tid+".json")).read_text())["cases"]
    assert len(list(candidates([{"path":"/","issues":[]}])))==1

def test_goal_routes(session):
    session.act({"op":"open"})
    session.page.set_content("""<input required><button onclick="document.querySelector('output').textContent='必填'">检查</button>
        <output></output><button onclick="sessionStorage.setItem('test','ok');location.href='/dashboard'">进入</button>""")
    a = session.act({"op":"observe"})
    first = session.act(action(a,"检查"))
    assert "必填" in first["text"]
    second = session.act(action(first,"进入"))
    assert second["path"]=="/dashboard" and session.act({"op":"reload"})["path"]=="/dashboard"
    assert session.page.evaluate("sessionStorage.getItem('test')")=="ok"
    branch = session.act({"op":"observe"})
    assert (second["path"],second["text"])==(branch["path"],branch["text"])

def test_session_identity(site,tmp_path):
    from uuid import uuid4
    from testpilot.workspace import configuration_state
    cfg=SimpleNamespace(configuration_id=str(uuid4()),auth=True)
    args=SimpleNamespace(project="demo")
    root=SimpleNamespace(local=tmp_path)
    state,status=configuration_state(tmp_path,args.project,cfg.configuration_id)
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"cookies":[{"name":"sample","value":"opaqueTestValue",
        "domain":"127.0.0.1","path":"/","expires":-1,"httpOnly":True,"secure":False,"sameSite":"Lax"}],"origins":[]}))
    old = state.read_bytes()
    with sync_playwright() as api:
        browser=api.chromium.launch(channel=os.getenv("TP_VERIFY_CHANNEL","chrome"))
        for selected in [True,False]:
            cfg.auth=selected
            ctx = browser.new_context(storage_state=local_identity(root,args,cfg,{}))
            assert bool(ctx.cookies(site))==selected
            ctx.close()
        browser.close()
    assert state.read_bytes()==old
