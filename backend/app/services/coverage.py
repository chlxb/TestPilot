"""Coverage of approved criteria by reviewed cases, independent of test runs."""
import json

from app.repositories.requirements import encode, require, found
from app.repositories.project import now
from app.services.requirement import current, snapshot
from app.adapters.engine.cases import verified_checks
from app.core.errors import ProjectError

CASES = """SELECT f.*,b.verification FROM formal_cases f LEFT JOIN case_bindings b
           ON b.project_id=f.project_id AND b.case_id=f.id WHERE f.project_id=?"""


def formal(row):
    return json.loads(row["content"]) | {"case_id":row["id"],"revision":row["revision"],
                                         "case_version":row["version"]}


def search(repo,pid,q="",module="",kind=""):
    with repo.transaction(pid) as db:
        items=[formal(row) for row in db.execute(CASES+" ORDER BY f.id",(pid,))]
        return [x for x in items if (not module or x["module"]==module)
                and (not kind or kind in x["types"])
                and q.casefold() in (x["title"]+" "+x["case_id"]).casefold()]


def link(repo,pid,rid,version,command):
    criterion,case_id=str(command.criterion),str(command.case_id)
    keys=(pid,rid,version,criterion,case_id)
    with repo.transaction(pid,True) as db:
        row=current(db,pid,rid)
        require(row["stage"]!="archived" and row["current_version"]==version and version>0,
                "请选择当前已确认版本")
        item=found(next((s for s in snapshot(db,pid,rid,version)["criteria"] if s["id"]==criterion),None))
        case=formal(found(db.execute(CASES+" AND f.id=?",(pid,case_id)).fetchone()))
        existing=db.execute("""SELECT * FROM requirement_links WHERE project_id=? AND rid=? AND version=?
                               AND criterion=? AND case_id=?""",keys).fetchone()
        if command.action=="link" and existing:
            return {"edit":row["edit"]}
        require(row["edit"]==command.base and case["case_version"]==command.case_version,
                "关联或用例已更新，请重新核对")
        basis=encode({"criterion_revision":item["revision"],"case":case})
        stamp=now()
        if command.action=="link":
            db.execute("INSERT INTO requirement_links VALUES(?,?,?,?,?,?,?)",(*keys,basis,stamp))
        elif command.action=="unlink":
            basis=found(existing)["basis"]
            db.execute("""DELETE FROM requirement_links WHERE project_id=? AND rid=? AND version=?
                          AND criterion=? AND case_id=?""",keys)
        else:
            found(existing)
            db.execute("""UPDATE requirement_links SET basis=?,changed=? WHERE project_id=? AND rid=?
                          AND version=? AND criterion=? AND case_id=?""",(basis,stamp,*keys))
        db.execute("INSERT INTO requirement_link_events VALUES(?,?,?,?,?,?,?,?)", (*keys,command.action,basis,stamp))
        db.execute("UPDATE requirements SET edit=edit+1,updated=? WHERE project_id=? AND id=?",(stamp,pid,rid))
        return {"edit":row["edit"]+1}


def coverage(materials,pid,rid,version):
    repo=materials.repo
    with repo.transaction(pid) as db:
        row=current(db,pid,rid)
        doc=snapshot(db,pid,rid,version)
        history=[dict(x) | {"basis":json.loads(x["basis"])} for x in db.execute(
            "SELECT * FROM requirement_link_events WHERE project_id=? AND rid=? AND version=? ORDER BY rowid",
            (pid,rid,version))]
        rows = detail_rows(db,pid,rid,version,doc)
        historical = row["stage"]=="archived" or row["current_version"]!=version
        result = {"version":version,"history":history,"edit":row["edit"],"criteria":rows,
                  "historical":historical}
    if historical:
        for entry in rows:
            for pair in entry["links"]:
                pair["case"]=pair["basis"]["case"]
                pair.pop("binding")
                pair.pop("review")
        return result
    checks = catalog(materials,pid,rows)
    result["counts"]=evaluate(rows,checks)
    return result


def detail_rows(db,pid,rid,version,doc):
    rows={x["id"]:x|{"links":[]} for x in doc["criteria"]}
    cases={r["id"]:r for r in db.execute(CASES,(pid,))}
    for link_row in db.execute("""SELECT * FROM requirement_links WHERE project_id=? AND rid=? AND version=?
                                  ORDER BY changed,case_id""",(pid,rid,version)):
        entry=rows[link_row["criterion"]]
        basis=json.loads(link_row["basis"])
        case=formal(cases[link_row["case_id"]])
        review=(entry["revision"]!=basis["criterion_revision"] or case["revision"]!=basis["case"]["revision"])
        entry["links"].append({"binding":json.loads(cases[link_row["case_id"]]["verification"] or "null"),"case":case,"basis":basis,"review":review,"changed":link_row["changed"]})
    return list(rows.values())


def catalog(materials,pid,rows):
    if not any(pair["binding"] for row in rows for pair in row["links"]):
        return {}
    try:
        return verified_checks(materials.engine,materials.projects.get(pid))
    except ProjectError:
        return None


def evaluate(rows,checks):
    counts=dict(total=len(rows),uncovered=0,waiting=0,review=0,ready=0,unknown=0)
    for row in rows:
        links=row["links"]
        for pair in links:
            binding=pair.pop("binding")
            case=pair["case"]
            if pair["review"]:
                reason="标准或用例行为已更改，需人工复核"
            elif not binding:
                reason="尚未绑定检查"
            elif checks is None:
                reason="引擎暂不可用，请重试"
            elif checks.get(case["case_id"])!=binding or binding["revision"]!=case["revision"]:
                reason="验证失效，请核对脚本并重新绑定"
            else:
                reason=""
            pair["reason"]=reason
            pair["verified"]=not reason
            pair["unknown"]=bool(checks is None and binding and not pair["review"])
        if not links:
            state="uncovered"
        elif any(p["review"] for p in links):
            state="review"
        elif any(p["verified"] for p in links):
            state="ready"
        elif any(p["unknown"] for p in links):
            state="unknown"
        else:
            state="waiting"
        row["status"]=state
        counts[state]+=1
    return counts


def aggregate(materials,pid,items,status):
    selected=[]
    with materials.repo.transaction(pid) as db:
        for item in items:
            if item["version"] and item["stage"]!="archived":
                rid=item["id"]
                doc=snapshot(db,pid,rid,item["version"])
                rows=detail_rows(db,pid,rid,item["version"],doc)
                selected.append((item,rows))
            else:
                item["coverage"]=None
    checks=catalog(materials,pid,[row for _,rows in selected for row in rows])
    for item,rows in selected:
        item["coverage"]=evaluate(rows,checks)
    return [item for item in items if not status or item["coverage"] and item["coverage"].get(status,0)]
