from pathlib import Path
from uuid import uuid4
import sqlite3

import pytest

from app.repositories import database
from app.repositories.project import ProjectRepository
from app.schemas.project import ProjectCreate
from app.repositories.requirements import Requirements
from app.core.errors import ProjectError


def uid():
    return str(uuid4())


@pytest.fixture
def project(tmp_path):
    repo = ProjectRepository(tmp_path / "trial.db")
    project = repo.complete(repo.reserve(ProjectCreate(name="隔离", code="trial"), "root")["id"])
    return Requirements(repo.database_path), project["id"]


def test_upgrade(tmp_path, monkeypatch):
    path = tmp_path / "prev.db"
    repo = Requirements(path)
    with repo.connection() as db, db:
        for table in reversed([row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'requirement_%'")]):
            db.execute("DROP TABLE " + table)
        db.execute("PRAGMA user_version=7")
        db.execute("INSERT INTO projects VALUES('p','trial','Trial','','a','b','ready',NULL)")
    with monkeypatch.context() as m:
        m.setattr("app.repositories.requirements.SOURCE_SCHEMA", "CREATE TABLE sample(id);invalid")
        with pytest.raises(sqlite3.DatabaseError), repo.connection():
            pass
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 7
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='sample'").fetchone()
    for _ in range(2):
        with repo.transaction("p") as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == database.SCHEMA_VERSION
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
            assert db.execute("SELECT code FROM projects").fetchone()[0] == "trial"


def test_bad_engine(monkeypatch, caplog):
    import hashlib
    import subprocess
    from types import SimpleNamespace
    from app.adapters.engine.materials import transfer
    engine = SimpleNamespace(root=".", python="python", timeout=1, environment=lambda: {},
                             checked_workspace=lambda: SimpleNamespace(arguments=lambda: []))
    aid, pid = uid(), uid()
    asset = dict(id=aid, size=6, digest=hashlib.sha256(b"secret").hexdigest())
    header = dict(status="ok", project_id=pid, project="trial", asset_id=aid,
                  relative=f"trial/requirements/managed/{aid}/original", size=6, sha256=asset["digest"])
    def fake(*args, **kwargs):
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(stdout=reply)
    monkeypatch.setattr(subprocess, "run", fake)
    import json
    for reply in [subprocess.TimeoutExpired([], 1), subprocess.CalledProcessError(2, []), b"invalid",
                  json.dumps(header | {"asset_id": uid()}).encode()+b"\nsecret",
                  json.dumps(header).encode()+b"\nwrong!", json.dumps(header).encode()+b"\nsecret1"]:
        with pytest.raises(ProjectError) as exc:
            transfer(engine, {"id":pid, "code":"trial"}, asset)
        assert exc.value.status == 503 and "secret" not in str(exc.value)
    assert "secret" not in caplog.text


from hashlib import sha256
from fastapi.testclient import TestClient
from app.core.config import load_settings
from app.main import create_app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("TP_WORKSPACE", str(tmp_path / "需求 空间"))
    monkeypatch.setenv("TP_PROJECTS_DIR", str(tmp_path / "独立 项目"))
    settings = load_settings().model_copy(update={"database_path":tmp_path/"api.db",
        "engine_root":Path(__file__).resolve().parents[2]/"proj", "api_prefix":"/api"})
    monkeypatch.setattr("app.main.load_settings", lambda: settings)
    client = TestClient(create_app())
    response = client.post("/api/projects", json={"name":"示例", "code":"trial"})
    assert response.status_code == 201, response.text
    return client, "/api/projects/" + response.json()["id"]


def plan(body, **kwargs):
    return dict(request_id=uid(), items=[dict(name="聊天",kind="text",size=len(body),
                                             digest=sha256(body).hexdigest())], **kwargs)


def save(api, body="最多 30 天", **kwargs):
    client, root = api
    base = root+"/requirement-batches/uploads"
    data = body.encode()
    request = plan(data, **kwargs)
    result = client.post(base, json=request)
    assert result.is_success, result.text
    item = result.json()["uploads"][0]
    url = base+"/"+request["request_id"]
    uploaded = client.put(url+"/"+item["asset_id"], content=data)
    assert uploaded.is_success, uploaded.text
    return client.post(url+"/publish").json()


def test_source_commit(api):
    client, root = api
    base = root+"/requirement-batches"
    first = save(api)
    original = first["sources"][0]
    bid = first["id"]
    data = plan(b"new", batch_id=bid, base=1)
    data["items"][0]["replaces"] = original["id"]
    prepare = client.post(base+"/uploads",json=data).json()
    assert client.post(base+"/uploads",json=data).json() == prepare
    url = base+"/uploads/"+data["request_id"]
    assert client.post(url+"/publish").status_code == 409
    aid = prepare["uploads"][0]["asset_id"]
    assert client.put(url+"/"+aid,content=b"bad").status_code == 422
    assert client.put(url+"/"+aid,content=b"new").is_success
    assert client.get(base+"/"+bid).json() == first
    assert client.put(url+"/"+aid,content=b"new").is_success
    for _ in range(2):
        assert client.post(url+"/publish").json() == prepare["manifest"]
    assert client.get(base+"/"+bid+"?version=1").json() == first
    path = "/requirement-batches/"+bid+"/versions/1/sources/"+original["asset_id"]
    assert client.get(root+path).content == "最多 30 天".encode()
    assert client.get("/api/projects/"+uid()+path).status_code == 404
    assert client.post(base+"/uploads",json=data | {"title":"冲突"}).status_code == 409
    assert client.post(base+"/uploads",json=data | {"items":[]}).status_code == 422


def test_formats(api, monkeypatch):
    from io import BytesIO
    from zipfile import ZipFile
    from base64 import b64decode
    from app.services.materials import check_content
    doc = BytesIO()
    with ZipFile(doc, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", '<w:document xmlns:w="urn:word"/>')
    png = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
    for kind, body in [("txt",b"notes"),("md",b"# notes"),("pdf",b"%PDF-1.7\n%%EOF"),
                       ("docx",doc.getvalue()),("png",png),("jpeg",b"\xff\xd8\xff"+b"q"*20+b"\xff\xd9")]:
        check_content(kind,body)
        with pytest.raises(ProjectError):
            check_content(kind,b"\0!bad")
    client, root = api
    base = root+"/requirement-batches"
    for patch in [dict(size=0), dict(kind="exe"), dict(name="../x"), dict(name="x.txt",kind="pdf"),
                  dict(size=21*1024**2)]:
        payload = plan(b"notes")
        payload["items"][0].update(patch)
        assert client.post(base+"/uploads",json=payload).status_code in (413,422)
    require_id = save(api)
    source = require_id["sources"][0]
    from app.repositories.project import ProjectRepository
    from app.main import load_settings
    cfg = load_settings()
    with Requirements(cfg.database_path).connection() as db:
        row = db.execute("SELECT reference FROM requirement_assets").fetchone()
        assert not Path(row["reference"]).is_absolute()
    import os
    (Path(os.environ["TP_PROJECTS_DIR"])/row["reference"]).write_bytes(b"broken")
    assert client.get(f"{base}/{require_id['id']}/versions/1/sources/{source['asset_id']}").status_code == 503
    assert client.get(base).json()["items"][0]["id"] == require_id["id"]


def test_review_foreign_keys(project):
    repo, pid = project
    with repo.transaction(pid, True) as db:
        db.execute("INSERT INTO requirements VALUES(?,?,1,0,'draft',1,?,?)", (pid,"one","{}","t"))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO requirements VALUES(?,?,1,0,'draft',1,?,?)", (pid,"two","{}","t"))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO requirement_versions VALUES(?,?,?,?,?)", (uid(),"one",1,"{}","t"))
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def draft(batch):
    ref = dict(batch_id=batch["id"], version=batch["version"],source=batch["sources"][0]["asset_id"],
               location="第1段", excerpt="")
    return dict(title="订单导出",module="订单管理",description="导出订单",sources=[ref],
                criteria=[dict(id=uid(),condition="打开",expected=x,sources=[ref]) for x in ["下限1","上限30"]],
                questions=[])


def test_manual(api):
    c,root = api
    path = root+"/requirements"
    doc = draft(save(api))
    second = draft(save(api,"补充说明"))
    doc["criteria"][1]["sources"] += second["sources"]
    a,b=[c.post(path,json=doc | {"title":title}).json() for title in ["导出","取消"]]
    url = path+"/"+a["id"]
    doc["criteria"].reverse()
    doc["criteria"].append(dict(id=uid(),condition="点击",expected="显示",sources=doc["sources"]))
    assert c.put(url,json={"base":1,"document":doc}).json()["draft"]["criteria"][0]["id"] == doc["criteria"][0]["id"]
    doc["criteria"].pop()
    assert c.put(url,json={"base":2,"document":doc}).is_success
    assert c.get(path+"?q=取消&stage=draft&module=订单管理").json()==[{
        k:v for k,v in b.items() if k not in ("draft","live")} | {"coverage":None}]
    assert c.get(url).json()["draft"]["criteria"][1]["sources"] == doc["sources"]
    assert c.get("/api/projects/"+uid()+"/requirements/"+a["id"]).status_code == 404
    doc["sources"][0]["source"]=uid()
    assert c.post(path,json=doc).status_code==404


def act(api,r,action,status=200,**extra):
    c,root=api
    res=c.post(root+"/requirements/"+r["id"]+"/reviews",json=dict(base=r["edit"],action=action,**extra))
    assert res.status_code==status,res.text
    return res.json()


def edit_doc(api,r,**fields):
    c,root=api
    doc = {k:v for k,v in r["draft"].items() if k!="confirmed"}
    doc["criteria"]=[{k:v for k,v in x.items() if k!="revision"} for x in doc["criteria"]]
    res=c.put(root+"/requirements/"+r["id"],json={"base":r["edit"],"document":doc|fields})
    assert res.is_success,res.text
    return res.json()


def approve(api,data):
    c,root=api
    r=c.post(root+"/requirements",json=data).json()
    return finish_review(api,r)


def finish_review(api,r):
    r=act(api,r,"submit")
    for x in r["draft"]["criteria"]:
        r=act(api,r,"confirm",criterion=x["id"])
    return act(api,r,"approve")


def test_review(api):
    c,root=api
    doc=draft(save(api))
    upper=doc["criteria"][1]["id"]
    q=dict(id=uid(),text="含上限？",affected=[upper],sources=doc["sources"])
    r=c.post(root+"/requirements",json=doc|{"questions":[q]}).json()
    r=act(api,r,"submit")
    act(api,r,"return",409,reason=" ")
    act(api,r,"confirm",409,criterion=upper)
    act(api,r,"approve",409)
    r=act(api,r,"return",reason="补充说明")
    r=edit_doc(api,r,questions=[q|{"answer":"含上限"}])
    r=act(api,r,"submit")
    for x in doc["criteria"]:
        r=act(api,r,"confirm",criterion=x["id"])
    doc["criteria"][1]["expected"]="上限50"
    r=edit_doc(api,r,criteria=doc["criteria"])
    assert r["draft"]["confirmed"]==[doc["criteria"][0]["id"]]
    act(api,r,"approve",409)
    r=act(api,r,"confirm",criterion=upper)
    assert act(api,r,"approve")["version"]==1
    detail=c.get(root+"/requirements/"+r["id"]).json()
    assert any(e["reason"]=="补充说明" for e in detail["events"])
    assert detail["live"]["questions"][0]["answer"]=="含上限"


def test_history(api):
    c,root=api
    first=approve(api,draft(save(api)))
    url=root+"/requirements/"+first["id"]
    work=act(api,first,"revise")
    old=draft_from(work["draft"])["criteria"]
    old[1]["expected"]="上限50"
    addition=old[0] | {"id":uid(),"expected":"不得为小数"}
    work=edit_doc(api,work,criteria=[old[1],addition])
    assert work["live"]==first["live"] and work["draft"]["confirmed"]==[]
    assert c.put(url,json={"base":work["edit"]-1,"document":draft_from(first["live"])}).status_code==409
    new=finish_review(api,work)
    act(api,work,"submit",409)
    assert new["version"]==2 and new["number"]==first["number"]
    assert [i["revision"] for i in new["live"]["criteria"]]==[2,1]
    assert c.get(url).json()["versions"][1]["document"]==first["live"]
    done=act(api,new,"archive")
    assert not c.get(root+"/requirements").json()
    assert c.get(root+"/requirements?stage=archived").json()[0]["id"]==first["id"]
    act(api,done,"revise",409)
    assert c.get(url).json()["live"]==new["live"]


def draft_from(doc):
    return {k:v for k,v in doc.items() if k!="confirmed"} | {
        "criteria":[{k:v for k,v in x.items() if k!="revision"} for x in doc["criteria"]]}


def suggestion(root,batch):
    aid=batch["sources"][0]["asset_id"]
    ref=dict(source=aid,location="第1段")
    entry=dict(key="orders",title="导出订单",module="订单管理",description="导出",
               sources=[ref],criteria=[dict(key="max",condition="查询",expected="最多30天",sources=[ref])],
               questions=[dict(text="导出当前页？",sources=[aid])])
    return dict(schema_version=1,project_id=root.split("/")[-1],batch_id=batch["id"],
                manifest_version=batch["version"],submission_id=uid(),
                readings=[dict(source=x["asset_id"],status="read") for x in batch["sources"]],
                suggestions=[entry])


def test_schema():
    from app.schemas.requirements import Submission
    from pydantic import ValidationError
    sample=suggestion("/"+uid(),dict(id=uid(),version=2,sources=[{"asset_id":uid()}]))
    assert Submission.model_validate(sample).model_dump(mode="json")==sample | {
        "readings":[sample["readings"][0] | {"reason":""}],
        "suggestions":[sample["suggestions"][0] | {"sources":[sample["suggestions"][0]["sources"][0]|{"excerpt":""}],
            "criteria":[sample["suggestions"][0]["criteria"][0] | {"sources":[sample["suggestions"][0]["sources"][0]|{"excerpt":""}]}]}]}
    for patch in [dict(schema_version=2),dict(suggestions=sample["suggestions"]*2),dict(command="bad"),
                  dict(readings=[{"source":uid(),"status":"unread"}]),dict(readings=sample["readings"]*2)]:
        with pytest.raises(ValidationError):
            Submission.model_validate(sample|patch)


def bridge(root,b):
    return root+f"/requirement-batches/{b['id']}/drafting/{b['version']}"


def test_manifest(api):
    c,root=api
    first=save(api,"内容绝不复制")
    other=save(api,"隔离内容")
    url=bridge(root,first)
    info=c.get(url).json()
    assert first["id"] in info["instruction"] and "内容绝不复制" not in info["instruction"]
    assert "127.0.0.1" not in info["instruction"] and "token" not in info["instruction"]
    assert c.get("/api"+info["sources"][0]["read"]).text=="内容绝不复制"
    assert c.get(url+"/sources/"+other["sources"][0]["asset_id"]).status_code==404
    assert c.get(url.replace(root,"/api/projects/"+uid())).status_code==404
    save(api,"补充",batch_id=first["id"],base=1)
    assert c.get(url).status_code==409
    assert not c.get(root+"/requirements").json()


def test_return(api):
    c,root=api
    batch=save(api)
    batch=save(api,"导出全部",batch_id=batch["id"],base=1)
    payload=suggestion(root,batch)
    a=payload["suggestions"][0]
    b=a|{"key":"cancel","title":"取消订单","criteria":[]}
    url=bridge(root,batch)+"/submissions"
    assert c.post(url,json=payload|{"stage":"approved"}).status_code==422
    assert c.post(url,json=payload|{"suggestions":[a,b|{"sources":[{"source":uid(),"location":"X"}]}]}).status_code==422
    assert not c.get(root+"/requirements").json()
    payload["readings"][1].update(status="partial",reason="第2页模糊")
    a["questions"][0]["sources"].append(batch["sources"][1]["asset_id"])
    payload["suggestions"].append(b)
    result=c.post(url,json=payload)
    assert result.is_success,result.text
    assert len(result.json()["items"])==2
    rows=c.get(root+"/requirements").json()
    assert len(rows)==2 and all(x["stage"]=="draft" and x["open_questions"]==2 for x in rows)
    payload.update(submission_id=uid(),suggestions=[])
    for reading in payload["readings"]:
        reading.update(status="unread",reason="需人工阅读")
    assert c.post(url,json=payload).json()["needs_input"]
    assert c.get(root+"/requirements").json()==rows
    history=c.get(root+"/requirement-batches/"+batch["id"]+"/suggestions").json()
    assert len(history[1]["items"])==2 and not history[0]["items"]


def test_retry_and_stale(api):
    c,root=api
    b=save(api)
    body=suggestion(root,b)
    url=bridge(root,b)+"/submissions"
    first=c.post(url,json=body).json()
    assert c.post(url,json=body).json()==first
    assert c.post(url,json=body|{"suggestions":[]}).status_code==409
    assert c.post(url,json=body|{"submission_id":uid()}).json()["items"]==first["items"]
    save(api,"新材料",batch_id=b["id"],base=1)
    assert c.post(url,json=body|{"submission_id":uid()}).status_code==409
    assert c.post(url,json=body).json()==first
    assert len(c.get(root+"/requirements").json())==1


def test_adoption(api):
    c,root=api
    b=save(api)
    url=bridge(root,b)+"/submissions"
    body=suggestion(root,b)
    item=c.post(url,json=body).json()["items"][0]
    detail=root+"/requirements/"+item["rid"]
    history=root+"/requirement-batches/"+b["id"]+"/suggestions"
    r=c.get(detail).json()
    edited=edit_doc(api,r,title="人工",questions=[])
    first=finish_review(api,edited)
    change=body["suggestions"][0] | {"description":"增加类型"}
    extras=[change|{"key":"other"},change|{"key":"third"}]
    res=c.post(url,json=body|dict(submission_id=uid(),suggestions=[change,*extras])).json()["items"]
    assert c.get(detail).json()["live"]==first["live"] and len(c.get(root+"/requirements").json())==1
    assert len(c.get(history).json()[0]["items"])==3
    decision=history+"/"+res[0]["id"]
    assert c.post(decision,json=dict(action="accept",base=1)).status_code==409
    merged=draft_from(first["live"])|{"description":"增加类型"}
    assert c.post(decision,json=dict(action="accept",base=first["edit"],document=merged)).is_success
    current=c.get(detail).json()
    assert current["live"]==first["live"] and current["draft"]["title"]=="人工"
    assert current["draft"]["questions"]==[]
    assert c.post(history+"/"+res[1]["id"],json=dict(action="ignore")).is_success
    assert c.post(history+"/"+res[2]["id"],json=dict(action="accept")).is_success
    assert len(c.get(root+"/requirements").json())==2
    assert c.post(decision,json=dict(action="accept",base=current["edit"])).status_code==409
    assert c.post(url,json=body|dict(submission_id=uid())).json()["items"][0]["rid"]==first["id"]
    assert c.get(detail).json()==current


def test_handoff_doc(api):
    import re
    c,root=api
    base=Path(__file__).resolve().parents[1]
    env={"c":c,"pid":root.split("/")[-1]}
    for p,marker in [(base/"README.md","## 需求资料"),(base.parent/"README.md","## 需求整理协议")]:
        example=re.findall(r'```python(.*?)```',p.read_text().split(marker)[1],re.S)[0]
        exec(example.replace("<项目ID>",env["pid"]).replace("import hashlib, uuid, httpx","import hashlib, uuid")
             .replace("httpx.","c."),env)
    assert c.get(root+"/requirements/"+env["reply"]["items"][0]["rid"]).json()["stage"]=="draft"


def test_link_foreign_keys(project):
    repo,pid=project
    with repo.transaction(pid,True) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO requirement_links VALUES(?,?,?,?,?,?,?)",(pid,uid(),1,uid(),uid(),"{}","t"))
        assert db.execute("SELECT count(*) FROM requirement_link_events").fetchone()[0]==0
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def official(api,title="搜索"):
    from app.repositories.case import CaseRepository
    from app.schemas.case import ReviewCommand
    from app.main import load_settings
    from test_cases import candidate
    repo=CaseRepository(load_settings().database_path)
    pid=api[1].split("/")[-1]
    cid=candidate(repo,pid,title=title)
    repo.review(pid,cid,ReviewCommand(action="approve",version=1))
    with repo.connection() as db:
        return dict(db.execute("SELECT * FROM formal_cases WHERE project_id=? AND candidate_id=?",(pid,cid)).fetchone())


def coverage_url(api,r):
    return api[1]+"/requirements/"+r["id"]+"/versions/"+str(r["version"])+"/coverage"


def link_case(api,r,rule,case,action="link",status=200):
    resp=api[0].post(coverage_url(api,r),json=dict(action=action,base=r["edit"],
             case_id=case["id"],case_version=case["version"],criterion=r["live"]["criteria"][rule]["id"]))
    assert resp.status_code==status,resp.text
    if status==200:
        r["edit"]=resp.json()["edit"]


def test_scope(api):
    c,root=api
    r=approve(api,draft(save(api)))
    a,b=official(api),official(api,"切换")
    base=root+"/requirement-cases"
    data=c.get(base+"?q=搜索").json()[0]
    assert data["case_id"]==a["id"]
    assert c.get(base,params=dict(q=a["id"],module=data["module"],kind=data["types"][0])).json()==[data]
    assert c.get(base+"?module=无").json()==[]
    for wrong in [a|{"id":a["candidate_id"]},a|{"id":uid()}]:
        link_case(api,r,0,wrong,status=404)
    link_case(api,r,0,a|{"version":10},status=409)
    link_case(api,r,0,a)
    link_case(api,r,0,a)
    link_case(api,r,1,a)
    link_case(api,r,1,b)
    link_case(api,r,1,b,"unlink")
    assert len(c.get(coverage_url(api,r)).json()["history"])==4
    link_case(api,r|{"version":0},1,b,status=409)
    link_case(api,r|{"edit":1},1,b,status=409)
    link_case(api,r|{"version":2},1,b,status=409)
    assert c.get(coverage_url(api,r).replace(root,"/api/projects/"+uid())).status_code==404


def test_targeted_review(api):
    c,root=api
    r=approve(api,draft(save(api)))
    a=official(api)
    for i in range(2):
        link_case(api,r,i,a)
    old=coverage_url(api,r)
    work=act(api,r,"revise")
    doc=draft_from(work["draft"])
    doc["criteria"][1]["expected"]="上限50"
    doc["criteria"].append(doc["criteria"][1]|{"id":uid(),"expected":"精度"})
    updated=finish_review(api,edit_doc(api,work,criteria=doc["criteria"]))
    url=coverage_url(api,updated)
    def reviews():
        return [link["review"] for row in c.get(url).json()["criteria"] for link in row["links"]]
    assert reviews()==[False,True]
    link_case(api,updated,1,a,"review")
    assert reviews()==[False,False]
    from app.main import load_settings
    with Requirements(load_settings().database_path).connection() as db,db:
        db.execute("UPDATE formal_cases SET version=version+1,content=json_set(content,'$.module','更新分类')")
        assert reviews()==[False,False]
    with Requirements(load_settings().database_path).connection() as db,db:
        db.execute("UPDATE formal_cases SET revision=revision+1,version=version+1")
    assert reviews()==[True,True]
    link_case(api,updated,0,a|{"version":a["version"]+2},"review")
    assert reviews()==[False,True]
    assert c.get(old).json()["criteria"][1]["links"][0]["basis"]["case"]["revision"]==1
    assert len(c.get(old).json()["history"])==2


def test_evidence(api,monkeypatch):
    from app.repositories.case import CaseRepository
    from app.main import load_settings
    c,root=api
    r=approve(api,draft(save(api)))
    a,b=official(api),official(api,"切换")
    repo=CaseRepository(load_settings().database_path)
    pid=root.split("/")[-1]
    url=coverage_url(api,r)
    def row():return c.get(url).json()["criteria"][0]
    assert row()["status"]=="uncovered"
    link_case(api,r,0,a)
    assert row()["status"]=="waiting"
    catalog={}
    calls=[]
    def fake(*args):
        calls.append(1)
        if catalog.get("offline"):
            raise ProjectError(503,"offline","不可用")
        return catalog
    monkeypatch.setattr("app.services.coverage.verified_checks",fake)
    for case in (a,b):
        check=dict(project_id=pid,case_id=case["id"],revision=1,verification_id=uid(),
                   node="tests/test_sample.py::test_"+str(len(catalog)),sha256="0"*64)
        repo.bind(pid,case["candidate_id"],1,check)
        catalog[case["id"]]=check
    assert row()["status"]=="ready"
    link_case(api,r,0,b|{"version":2})
    check=catalog.pop(b["id"])
    mixed=row()
    assert mixed["status"]=="ready" and sum(bool(p["reason"]) for p in mixed["links"])==1
    catalog["offline"]=True
    assert row()["status"]=="unknown"
    catalog.clear()
    assert row()["status"]=="waiting"
    catalog[b["id"]]=check
    assert row()["status"]=="ready"
    before=len(calls)
    assert c.get(root+"/requirements").json()[0]["coverage"]==c.get(url).json()["counts"]
    assert len(calls)==before+2


def test_counts(api,monkeypatch):
    from app.repositories.case import CaseRepository
    from app.main import load_settings
    c,root=api
    b=save(api)
    doc=draft(b)
    doc["criteria"]=[doc["criteria"][0]|{"id":uid(),"expected":str(i)} for i in range(5)]
    r=approve(api,doc)
    a,b=official(api),official(api,"清除")
    repo=CaseRepository(load_settings().database_path)
    pid=root.split("/")[-1]
    for i in (0,1,3):
        link_case(api,r,i,a)
    link_case(api,r,2,b)
    check=dict(project_id=pid,case_id=a["id"],revision=1,verification_id=uid(),node="tests/test_sample.py::test_count",
               sha256="0"*64)
    repo.bind(pid,a["candidate_id"],1,check)
    monkeypatch.setattr("app.services.coverage.verified_checks", lambda *_:{a["id"]:check})
    work=act(api,r,"revise")
    items=draft_from(work["draft"])["criteria"]
    items[3]["expected"]="已变更"
    r=finish_review(api,edit_doc(api,work,criteria=items))
    url=root+"/requirements"
    counts=dict(total=5,ready=2,review=1,waiting=1,uncovered=1,unknown=0)
    assert c.get(url+"?gap=uncovered").json()[0]["coverage"]==counts
    assert c.get(coverage_url(api,r)).json()["counts"]==counts
    assert c.get(url+"?gap=unknown").json()==[]
    assert c.get(root+"/test-tasks").json()==[]
    act(api,r,"archive")
    assert c.get(url+"?stage=archived").json()[0]["coverage"] is None


def test_revision_preserves_unaffected_approvals(api):
    v1=approve(api,draft(save(api)))
    copy=act(api,v1,"revise")
    doc=draft_from(copy["draft"])
    doc["criteria"][1]["expected"]="最多 50 条"
    work=edit_doc(api,copy,criteria=doc["criteria"])
    assert work["draft"]["confirmed"]==[doc["criteria"][0]["id"]]
    r=act(api,work,"submit")
    act(api,r,"approve",409)
    r=act(api,r,"confirm",criterion=doc["criteria"][1]["id"])
    assert act(api,r,"approve")["version"]==2
