"""Work copies and immutable business revisions. All edits use optimistic concurrency."""
from hashlib import sha256
import json
from uuid import uuid4

from app.repositories.project import now
from app.repositories.requirements import encode, found, require


def citations(doc):
    for part in [doc, *doc["criteria"], *doc["questions"]]:
        yield from part["sources"]


def verify_sources(db, pid, doc):
    seen = set()
    for ref in citations(doc):
        key = ref["batch_id"], ref["version"], ref["source"]
        if key not in seen:
            found(db.execute("""SELECT 1 FROM requirement_manifests m,json_each(m.content,'$.sources') s
                            WHERE m.project_id=? AND m.batch=? AND m.version=?
                            AND json_extract(s.value,'$.asset_id')=?""", (pid, *key)).fetchone())
            seen.add(key)
    return seen


def fingerprint(item, questions):
    related = [q for q in questions if not q["affected"] or item["id"] in q["affected"]]
    # Revision is assigned at approval, never entered by the reviewer.
    content = {k:v for k,v in item.items() if k!="revision"}
    return sha256(encode([content, related]).encode()).hexdigest()


def current(db, pid, rid):
    return found(db.execute("SELECT * FROM requirements WHERE project_id=? AND id=?", (pid,rid)).fetchone())


def snapshot(db, pid, rid, version):
    row = found(db.execute("""SELECT content FROM requirement_versions
        WHERE project_id=? AND rid=? AND version=?""", (pid,rid,version)).fetchone())
    return json.loads(row["content"])


def index_sources(db, pid, rid, version, doc):
    refs = verify_sources(db, pid, doc)
    db.execute("DELETE FROM requirement_refs WHERE project_id=? AND rid=? AND version=?", (pid,rid,version))
    db.executemany("INSERT INTO requirement_refs VALUES (?,?,?,?,?,?)",
                   [(pid,rid,version,*key) for key in refs])


def record(db, row, action, reason="", criterion=None):
    stamp = now()
    db.execute("INSERT INTO requirement_events VALUES(?,?,?,?,?,?,?)",
               (row["project_id"],row["id"],row["edit"],action,
                encode({"reason":reason,"criterion":criterion}),row["current_version"],stamp))


def create_draft(db, pid, doc):
    rid = str(uuid4())
    index = db.execute("SELECT coalesce(max(number),0)+1 FROM requirements WHERE project_id=?", (pid,)).fetchone()[0]
    db.execute("INSERT INTO requirements VALUES(?,?,?,0,'draft',1,?,?)",(pid,rid,index,encode(doc),now()))
    index_sources(db,pid,rid,0,doc)
    record(db,current(db,pid,rid),"create")
    return rid


def summary(db, row):
    version = row["current_version"]
    live = snapshot(db,row["project_id"],row["id"],version) if version else None
    work = json.loads(row["draft"]) if row["draft"] else None
    display = work or live
    return {"id":row["id"], "number":f"REQ-{row['number']:04}", "edit":row["edit"],
            "stage":row["stage"], "version":version, "updated":row["updated"],
            "title":display["title"], "module":display["module"],
            "open_questions":sum(not q["answer"] for q in display["questions"]),
            "live":live, "draft":work}


class ReviewService:
    def __init__(self, materials):
        self.materials = materials
        self.repo = materials.repo

    def list(self, pid, q="", module="", stage=""):
        with self.repo.transaction(pid) as db:
            rows = db.execute("SELECT * FROM requirements WHERE project_id=? ORDER BY updated DESC", (pid,))
            results = []
            for row in rows:
                item = summary(db,row)
                if stage and stage != item["stage"] or not stage and item["stage"] == "archived":
                    continue
                if module and module != item["module"]:
                    continue
                if q.casefold() not in (item["number"]+" "+item["title"]).casefold():
                    continue
                results.append({k:v for k,v in item.items() if k not in ("live","draft")})
            return results

    def detail(self,pid,rid):
        with self.repo.transaction(pid) as db:
            item = summary(db,current(db,pid,rid))
            item["versions"] = [dict(version=v["version"],created=v["created"],document=json.loads(v["content"]))
                                for v in db.execute("SELECT * FROM requirement_versions WHERE project_id=? AND rid=? ORDER BY version DESC",
                                                    (pid,rid))]
            item["events"] = [dict(r) | json.loads(r["note"]) for r in db.execute(
                "SELECT * FROM requirement_events WHERE project_id=? AND rid=? ORDER BY edit DESC",(pid,rid))]
            return item

    def create(self,pid,data):
        doc = data.model_dump(mode="json") | {"confirmed":[]}
        with self.repo.transaction(pid,True) as db:
            rid = create_draft(db,pid,doc)
            return summary(db,current(db,pid,rid))

    def update(self,pid,rid,data):
        with self.repo.transaction(pid,True) as db:
            row = current(db,pid,rid)
            require(row["edit"] == data.base and row["stage"] in ("pending","draft"), "版本冲突，请核对当前草稿")
            doc = data.document.model_dump(mode="json")
            previous = json.loads(row["draft"])
            hashes = {fingerprint(x,previous["questions"]) for x in previous["criteria"]
                      if x["id"] in previous["confirmed"]}
            doc["confirmed"] = [x["id"] for x in doc["criteria"] if fingerprint(x,doc["questions"]) in hashes]
            self.save(db,row,doc,"edit",row["stage"])
            return summary(db,current(db,pid,rid))

    def save(self, db, row, doc, action, stage, reason="", criterion=None):
        pid,rid = row["project_id"],row["id"]
        if doc:
            index_sources(db,pid,rid,0,doc)
        db.execute("""UPDATE requirements SET edit=edit+1,draft=?,stage=?,updated=?
                      WHERE project_id=? AND id=?""", (encode(doc) if doc else None,stage,now(),pid,rid))
        record(db,current(db,pid,rid),action,reason,criterion)


    def review(self,pid,rid,data):
        action = data.action
        if action == "approve":
            # Do not hold a SQLite write lock during CLI reads.
            with self.repo.transaction(pid) as db:
                before = current(db,pid,rid)
                require(before["edit"] == data.base and before["stage"] == "pending")
                refs = verify_sources(db,pid,json.loads(before["draft"]))
            for ref in refs:
                self.materials.read(pid,*ref)
        with self.repo.transaction(pid,True) as db:
            row = current(db,pid,rid)
            require(row["edit"] == data.base and row["stage"] != "archived")
            stage = row["stage"]
            doc = json.loads(row["draft"]) if row["draft"] else None
            key = str(data.criterion) if data.criterion else None
            if action == "submit":
                require(stage == "draft", "仅草稿可送审")
                stage = "pending"
            elif action == "return":
                require(stage == "pending" and data.reason, "请填写退回理由并核对状态")
                stage = "draft"
            elif action == "confirm":
                require(stage == "pending", "请先送审")
                criterion = found(next((x for x in doc["criteria"] if x["id"] == key),None))
                require(criterion["condition"] and criterion["expected"] and criterion["sources"],
                        "请补齐条件、预期和来源")
                require(all(q["answer"] or q["affected"] and key not in q["affected"] for q in doc["questions"]),
                        "请先解决影响此项的问题")
                if key not in doc["confirmed"]:
                    doc["confirmed"].append(key)
            elif action == "approve":
                require(doc["title"] and doc["module"] and doc["description"], "请补齐标题、模块和描述")
                require(doc["criteria"] and all(x["id"] in doc["confirmed"] for x in doc["criteria"]),
                        "请逐条核对标准")
                require(all(q["answer"] for q in doc["questions"]), "请处理所有问题")
                self.approve(db,row,doc)
                doc,stage = None,"approved"
            elif action == "revise":
                require(stage == "approved", "请基于现行版本修订")
                doc = snapshot(db,pid,rid,row["current_version"])
                stage = "draft"
            elif action == "archive":
                require(stage == "approved", "仅已确认需求可归档")
                stage = "archived"
            self.save(db,row,doc,action,stage,data.reason,key)
            return summary(db,current(db,pid,rid))

    def approve(self,db,row,doc):
        pid,rid,previous = row["project_id"],row["id"],row["current_version"]
        version = previous+1
        last = snapshot(db,pid,rid,previous) if previous else {"criteria":[]}
        prior = {x["id"]:x for x in last["criteria"]}
        for item in doc["criteria"]:
            old = prior.get(item["id"])
            changed = not old or any(item[key] != old[key] for key in ("condition","expected"))
            item["revision"] = (old["revision"] if old else 0) + int(changed)
        db.execute("INSERT INTO requirement_versions VALUES(?,?,?,?,?)",(pid,rid,version,encode(doc),now()))
        db.execute("UPDATE requirement_refs SET version=? WHERE project_id=? AND rid=? AND version=0",
                   (version,pid,rid))
        # Inherit the reviewed baseline, never silently bless new behavior.
        for item in doc["criteria"]:
            db.execute("""INSERT INTO requirement_links SELECT project_id,rid,?,criterion,case_id,basis,changed
                       FROM requirement_links WHERE project_id=? AND rid=? AND version=? AND criterion=?""",
                       (version,pid,rid,previous,item["id"]))
        db.execute("""INSERT INTO requirement_link_events SELECT project_id,rid,version,criterion,case_id,
                   'inherit',basis,? FROM requirement_links WHERE project_id=? AND rid=? AND version=?""",
                   (now(),pid,rid,version))
        db.execute("UPDATE requirements SET current_version=? WHERE project_id=? AND id=?", (version,pid,rid))
