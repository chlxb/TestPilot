"""Persist exploration observations separately from human edits."""
import json
import re
from hashlib import sha256
from uuid import uuid4

from app.core.errors import ProjectError
from app.repositories.database import Database
from app.repositories.project import now


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(entry):
    return sha256(encode([entry[k] for k in ("kind", "path", "title", "steps", "expected")]).encode()).hexdigest()


ROUTES = {
    "/dashboard": "工作台", "/projects": "项目管理", "/test-configurations": "测试配置",
    "/execution/explore": "探索测试", "/execution/regression": "回归测试",
    "/tasks": "任务管理", "/reports": "测试报告", "/assets/cases": "用例管理",
}
SUGGESTIONS = {
    "边界值": r"边界|上界|下界|上下界|上下限|范围校验",
    "输入校验": r"页数|小数|必填|输入校验",
    "搜索": r"搜索|查询结果", "交互": r"弹窗|切换|关闭|取消|放弃",
    "键盘操作": r"Escape|键盘", "数据保持": r"刷新|恢复|保留原值",
    "跨页面流程": r"双向|定位|跳转", "资源加载": r"资源|图标",
}


def initial_draft(entry):
    path = entry["path"].split("?", 1)[0].removeprefix("/#")
    module = entry.get("module") or ROUTES.get(path, "待分类")
    content = entry["title"] + " " + entry["steps"]
    inferred = [label for label, pattern in SUGGESTIONS.items() if re.search(pattern, content)]
    if "搜索" in inferred:
        inferred.insert(0, "功能")
    labels = entry.get("types") or inferred
    return {k: entry[k] for k in ("title", "steps", "expected")} | {
        "module": module, "types": list(dict.fromkeys(labels))
    }


class CaseRepository(Database):
    def register(self, pid, sources):
        with self.connection() as db, db:
            db.execute("BEGIN IMMEDIATE")
            for task, entries in sources:
                if task["project_id"] != pid:
                    raise ProjectError(404, "task_not_found", "来源任务不存在")
                for position, item in enumerate(entries):
                    if db.execute("SELECT 1 FROM case_observations WHERE project_id=? AND task_id=? AND position=?",
                                  (pid, task["id"], position)).fetchone():
                        continue
                    entry = item.model_dump(exclude_none=True)
                    cid = self.identify(db, pid, entry)
                    db.execute("INSERT INTO case_observations VALUES(?,?,?,?,?)",
                               (pid, task["id"], position, cid, encode(entry)))

    @staticmethod
    def identify(db, pid, entry):
        key = fingerprint(entry)
        scenario = entry.get("scenario_key")
        exact = db.execute("SELECT * FROM case_candidates WHERE project_id=? AND fingerprint=?", (pid, key)).fetchone()
        if exact and (not scenario or exact["scenario"] in (None, scenario)):
            if scenario and not exact["scenario"]:
                db.execute("UPDATE case_candidates SET scenario=? WHERE project_id=? AND id=?", (scenario, pid, exact["id"]))
            return exact["id"]

        related = None
        if scenario:
            # Identical behavior may gain a new display title. Preserve human decisions.
            matches = list(db.execute("""SELECT c.* FROM case_candidates c LEFT JOIN formal_cases f
                ON f.project_id=c.project_id AND f.candidate_id=c.id
                WHERE c.project_id=? AND c.scenario=? ORDER BY f.version DESC,c.rowid DESC""", (pid, scenario)))
            for item in matches:
                original = json.loads(item["source"])
                if all(original[k] == entry[k] for k in ("steps", "expected")):
                    return item["id"]
            if matches and matches[0]["state"] == "approved":
                related = matches[0]["id"]
            if exact:
                key = sha256(encode([scenario, key]).encode()).hexdigest()
                other = db.execute("SELECT id FROM case_candidates WHERE project_id=? AND fingerprint=?", (pid, key)).fetchone()
                if other:
                    return other["id"]
        cid = str(uuid4())
        draft = initial_draft(entry)
        if related:
            parent = json.loads(matches[0]["draft"])
            draft.update(module=parent["module"], types=parent["types"])
        db.execute("""INSERT INTO case_candidates(project_id,id,fingerprint,scenario,source,draft,state,related_id)
                      VALUES(?,?,?,?,?,?,'pending',?)""",
                   (pid, cid, key, scenario, encode(entry), encode(draft), related))
        db.executemany("INSERT INTO case_types VALUES(?,?,?)", [(pid, cid, label) for label in set(draft["types"])])
        return cid

    def list(self, pid):
        with self.connection() as db:
            rows = db.execute("""
                SELECT c.*,o.original,o.task_id,t.name AS task_name,t.created_at,
                       f.id AS case_id,f.version AS case_version,f.revision,f.content,b.verification
                FROM case_candidates c JOIN case_observations o
                  ON (c.project_id,c.id)=(o.project_id,o.candidate_id)
                JOIN test_tasks t ON (t.project_id,t.id)=(o.project_id,o.task_id)
                LEFT JOIN formal_cases f ON (f.project_id,f.candidate_id)=(c.project_id,c.id)
                LEFT JOIN case_bindings b ON (b.project_id,b.case_id)=(f.project_id,f.id)
                WHERE c.project_id=? ORDER BY t.created_at DESC,t.id DESC,o.position""", (pid,))
            cases = {}
            for row in rows:
                cid = row["id"]
                original = json.loads(row["original"])
                if cid not in cases:
                    cases[cid] = {**original, **json.loads(row["draft"]), "id": cid, "version": row["version"],
                                  "state": row["state"], "related_id": row["related_id"], "task_id": row["task_id"],
                                  "task_name": row["task_name"], "created_at": row["created_at"], "observations": 0,
                                  "case_id": row["case_id"], "case_version": row["case_version"],
                                  "revision": row["revision"], "sources": [],
                                  "official": json.loads(row["content"]) if row["content"] else None,
                                  "binding": json.loads(row["verification"]) if row["verification"] else None}
                item = cases[cid]
                item["observations"] += 1
                item["sources"].append({"task_id": row["task_id"], "name": row["task_name"],
                                        "created_at": row["created_at"], "original": original})
            return list(cases.values())

    @staticmethod
    def current(db, pid, cid, version):
        row = db.execute("SELECT * FROM case_candidates WHERE project_id=? AND id=?", (pid, cid)).fetchone()
        if not row:
            raise ProjectError(404, "case_not_found", "用例不存在")
        if row["version"] != version:
            raise ProjectError(409, "case_changed", "记录已更新，请刷新后核对")
        return row

    def history(self, pid, cid):
        with self.connection() as db:
            return [dict(row) | {"content": json.loads(row["content"])} for row in db.execute(
                "SELECT * FROM case_reviews WHERE project_id=? AND candidate_id=? ORDER BY version DESC", (pid, cid)
            )]

    def review(self, pid, cid, data):
        transitions = {
            "pending": {"edit": "pending", "approve": "approved", "return": "returned",
                        "reject": "rejected", "link": "pending"},
            "returned": {"edit": "returned", "submit": "pending"},
            "rejected": {"restore": "pending"},
            "approved": {"edit": "pending"},
        }
        with self.connection() as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = self.current(db, pid, cid, data.version)
            state = transitions.get(row["state"], {}).get(data.action)
            if not state:
                raise ProjectError(409, "invalid_transition", "当前评审状态不支持此操作")
            if data.action in ("reject", "return") and not data.reason:
                raise ProjectError(422, "reason_required", "退回或驳回时请填写原因")
            draft = json.loads(row["draft"])
            if data.draft:
                if data.action not in ("edit", "approve", "submit"):
                    raise ProjectError(422, "unexpected_edit", "请先保存修改")
                draft = data.draft.model_dump()
                draft["types"] = list(dict.fromkeys(draft["types"]))
                if any(not label or len(label) > 40 for label in draft["types"]):
                    raise ProjectError(422, "invalid_type", "类型不能为空且最多 40 个字符")
            elif data.action == "edit":
                raise ProjectError(422, "draft_required", "请选择修改内容")
            related = row["related_id"]
            if data.action == "link":
                if db.execute("SELECT 1 FROM formal_cases WHERE project_id=? AND candidate_id=?", (pid, cid)).fetchone():
                    raise ProjectError(409, "already_formal", "已有正式身份的用例不能关联至其他用例")
                target = self.current(db, pid, data.related_id, data.related_version)
                if target["state"] != "approved" or target["id"] == cid:
                    raise ProjectError(409, "invalid_revision", "请选择当前已批准版本")
                related = target["id"]
            version = data.version + 1
            doc = encode(draft)
            db.execute("""UPDATE case_candidates SET state=?,version=?,draft=?,related_id=?
                          WHERE project_id=? AND id=?""", (state, version, doc, related, pid, cid))
            db.execute("DELETE FROM case_types WHERE project_id=? AND candidate_id=?", (pid, cid))
            db.executemany("INSERT INTO case_types VALUES(?,?,?)", [(pid, cid, label) for label in draft["types"]])
            db.execute("INSERT INTO case_reviews VALUES(?,?,?,?,?,?,?)",
                       (pid, cid, version, data.action, data.reason, doc, now()))
            if data.action == "approve":
                self.publish(db, pid, cid, related, draft)
            return {"id": cid, "version": version, "state": state}

    @staticmethod
    def publish(db, pid, cid, related, draft):
        previous = db.execute("SELECT * FROM formal_cases WHERE project_id=? AND candidate_id=?",
                              (pid, related or cid)).fetchone()
        if not previous:
            if related:
                raise ProjectError(409, "stale_revision", "原正式用例已有新版本，请重新确认关联")
            db.execute("INSERT INTO formal_cases VALUES(?,?,?,1,1,?)", (pid, str(uuid4()), cid, encode(draft)))
            return
        old = json.loads(previous["content"])
        changed = any(old[key] != draft[key] for key in ("steps", "expected"))
        db.execute("""UPDATE formal_cases SET candidate_id=?,revision=revision+?,version=version+1,content=?
                      WHERE project_id=? AND id=?""", (cid, int(changed), encode(draft), pid, previous["id"]))
        if related:
            db.execute("UPDATE case_candidates SET state='linked',version=version+1 WHERE project_id=? AND id=?",
                       (pid, related))
        if changed:
            db.execute("DELETE FROM case_bindings WHERE project_id=? AND case_id=?", (pid, previous["id"]))

    def bind(self, pid, cid, version, verification):
        with self.connection() as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM formal_cases WHERE project_id=? AND candidate_id=?", (pid, cid)).fetchone()
            if not row:
                raise ProjectError(404, "case_not_found", "未找到正式用例")
            if (row["version"] != version or row["id"] != verification["case_id"]
                    or row["revision"] != verification["revision"] or verification["project_id"] != pid):
                raise ProjectError(409, "verification_changed", "用例或验证记录发生变化，请刷新后确认")
            key = (pid, row["id"])
            if db.execute("SELECT 1 FROM case_bindings WHERE project_id=? AND case_id<>? AND node=?",
                          (*key, verification["node"])).fetchone():
                raise ProjectError(409, "node_occupied", "该检查已被其他正式用例关联")
            db.execute("""INSERT INTO case_bindings VALUES(?,?,?,?)
                        ON CONFLICT(project_id,case_id) DO UPDATE SET node=excluded.node,
                        verification=excluded.verification""", (*key, verification["node"], encode(verification)))
            db.execute("UPDATE formal_cases SET version=version+1 WHERE project_id=? AND id=?", key)
            return {"case_id": row["id"], "case_version": version + 1, "binding": verification}
