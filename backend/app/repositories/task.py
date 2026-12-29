import json
import sqlite3
from app.repositories import goal
from app.repositories.regression import checksum, selection, snapshots, resolve
from uuid import uuid4

from app.core.errors import ProjectError
from app.repositories.database import Database
from app.repositories.configuration import ConfigurationRepository
from app.repositories.project import now
from app.schemas.task import TaskCreate

ACTIVE = ("running", "cancelling")
TERMINAL = ("completed", "failed", "cancelled", "interrupted")


class TaskRepository(Database):
    @staticmethod
    def find(connection, project_id, task_id):
        row = connection.execute("SELECT * FROM test_tasks WHERE project_id=? AND id=?", (project_id, task_id)).fetchone()
        if row is None:
            raise ProjectError(404, "task_not_found", "测试任务不存在")
        return row

    def get(self, project_id, task_id):
        with self.connection() as connection:
            return self.find(connection, project_id, task_id)

    def list(self, project_id, reports_only=False):
        with self.connection() as connection:
            ConfigurationRepository.project(connection, project_id)
            query = "SELECT * FROM test_tasks WHERE project_id=?"
            if reports_only:
                query += " AND report_path IS NOT NULL"
            return list(connection.execute(query + " ORDER BY created_at DESC,id DESC", (project_id,)))

    def proof(self, task_id):
        with self.connection() as db:
            row = db.execute("SELECT digest FROM regression_proofs WHERE task_id=?", (task_id,)).fetchone()
            return row[0] if row else None

    def details(self, row):
        result = dict(row)
        if row["mode"] == "regression":
            with self.connection() as db:
                result["cases"] = snapshots(db, row["id"])
        if row["mode"] == "goal_explore":
            with self.connection() as db:
                result["goal"] = goal.details(db, row["id"])
        if row["counts"]:
            result["counts"] = json.loads(row["counts"])
        return result

    def verification(self, pid):
        from app.adapters.engine.cases import verified_checks
        with self.connection() as db:
            project = ConfigurationRepository.project(db, pid, ready=True)
        return verified_checks(self.engine, project)

    def revalidate(self, task):
        checks = self.verification(task["project_id"])
        with self.connection() as db:
            current = resolve(db, task["project_id"], [c["case_id"] for c in task["cases"]], checks)
        if checksum(selection(current)) != task["selection_digest"]:
            raise ProjectError(409, "selection_changed", "检查关联已变化，整批停止")

    def preview(self, pid, task_id):
        source = self.get(pid, task_id)
        if source["mode"] == "goal_explore" and source["state"] in (*TERMINAL, "awaiting_claim"):
            with self.connection() as db:
                config = dict(ConfigurationRepository.configuration(db,pid,source["configuration_id"]))
                data = goal.retry_input(db,source,str(uuid4()),config)
                current = goal.freeze(db,pid,config,data)
                return {"cases":[], "configuration":config,"goal":current,
                        "confirmation":checksum([task_id,current,config])}
        if source["state"] not in TERMINAL or source["mode"] != "regression":
            raise ProjectError(409, "invalid_source", "请选择终态回归任务")
        checks = self.verification(pid)
        with self.connection() as db:
            originals = snapshots(db, task_id)
            ids = [item["case_id"] for item in originals]
            config = dict(ConfigurationRepository.configuration(db, pid, source["configuration_id"]))
            current = resolve(db, pid, ids, checks)
            return {"cases": current, "configuration": config, "confirmation": checksum([task_id, current, config])}

    def submit(self, project_id, data: TaskCreate, rerun_of=None):
        signature = checksum([data.model_dump(exclude=set() if data.goal else {"goal"}), rerun_of])
        checks = {}
        if data.mode == "regression":
            with self.connection() as db:
                old = db.execute("SELECT * FROM test_tasks WHERE project_id=? AND request_id=?",
                                 (project_id, data.request_id)).fetchone()
                if old:
                    if old["request_digest"] != signature:
                        raise ProjectError(409, "request_conflict", "提交标识对应不同清单")
                    return old, False
            checks = self.verification(project_id)
        with self.connection() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute("SELECT * FROM test_tasks WHERE project_id=? AND request_id=?",
                                          (project_id, data.request_id)).fetchone()
            if existing:
                if existing["request_digest"] and existing["request_digest"] != signature:
                    raise ProjectError(409, "request_conflict", "提交标识对应不同清单")
                if tuple(existing[key] for key in ("configuration_id", "name", "mode", "page_limit", "headed", "rerun_of")) != (
                        data.configuration_id, data.name, data.mode, data.page_limit, data.headed, rerun_of):
                    raise ProjectError(409, "request_conflict", "提交标识对应不同任务")
                return existing, False
            project = ConfigurationRepository.project(connection, project_id, ready=True)
            config = ConfigurationRepository.configuration(connection, project_id, data.configuration_id)
            snapshot = goal.freeze(connection, project_id, config, data) if data.goal else None
            if snapshot and rerun_of and self.find(connection, project_id, rerun_of)["state"] not in (*TERMINAL, "awaiting_claim"):
                raise ProjectError(409, "goal_active", "源任务仍在运行")
            if snapshot and rerun_of and checksum([rerun_of,snapshot,dict(config)]) != data.confirmation:
                raise ProjectError(409,"goal_changed","配置或标准已变化，请重新核对")
            frozen = []
            if data.mode == "regression":
                frozen = resolve(connection, project_id, data.case_ids, checks, data.versions)
                if rerun_of:
                    previous_ids = [item["case_id"] for item in snapshots(connection, rerun_of)]
                    if previous_ids != data.case_ids or data.confirmation != checksum([rerun_of, frozen, dict(config)]):
                        raise ProjectError(409, "rerun_changed", "清单或配置已变化，请重新预览")
                elif data.confirmation:
                    raise ProjectError(422, "unexpected_confirmation", "新任务无需重跑确认")
            identifier = str(uuid4())
            timestamp = now()
            connection.execute(
                """INSERT INTO test_tasks(id,project_id,configuration_id,request_id,rerun_of,name,mode,page_limit,headed,
                  project_code,project_name,configuration_name,url,browser_channel,auth_mode,state,created_at,updated_at)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (identifier, project_id, config["id"], data.request_id, rerun_of, data.name, data.mode,
                 data.page_limit, data.headed, project["code"], project["name"], config["name"], snapshot["url"] if snapshot else config["url"],
                 config["browser_channel"], snapshot["auth_mode"] if snapshot else config["auth_mode"],
                 "queued", timestamp, timestamp))
            if snapshot and rerun_of:
                connection.execute("""UPDATE test_tasks SET state='cancelled',result='unavailable',updated_at=?,finished_at=?
                    WHERE id=? AND project_id=? AND state='awaiting_claim'""",
                    (timestamp,timestamp,rerun_of,project_id))
            if snapshot:
                goal.save(connection, identifier, snapshot)
            connection.execute("UPDATE test_tasks SET request_digest=?,selection_digest=?,confirmation=? WHERE id=?",
                               (signature, checksum(selection(frozen)) if frozen else None, data.confirmation, identifier))
            connection.executemany("INSERT INTO regression_items VALUES(?,?,?,?)",
                [(identifier, index, item["case_id"], json.dumps(item, ensure_ascii=False))
                 for index,item in enumerate(frozen)])
            return self.find(connection, project_id, identifier), True

    def rerun(self, project_id, task_id, request_id, confirmation=None):
        old = self.get(project_id, task_id)
        if old["state"] not in TERMINAL and old["state"] != "awaiting_claim":
            raise ProjectError(409, "task_active", "仅能重新执行已结束任务")
        if old["mode"] == "goal_explore":
            with self.connection() as db:
                prior = db.execute("SELECT * FROM test_tasks WHERE project_id=? AND request_id=?",
                                   (project_id,request_id)).fetchone()
                if prior:
                    if prior["rerun_of"]==task_id and prior["confirmation"]==confirmation:
                        return prior,False
                    raise ProjectError(409,"goal_conflict","提交标识冲突")
                config = ConfigurationRepository.configuration(db,project_id,old["configuration_id"])
                data = goal.retry_input(db,old,request_id,config)
            return self.submit(project_id,data.model_copy(update={"confirmation":confirmation}),task_id)
        if old["mode"] == "regression":
            if not confirmation:
                raise ProjectError(409, "preview_required", "请先核对重跑清单")
            with self.connection() as db:
                previous = db.execute("SELECT * FROM test_tasks WHERE project_id=? AND request_id=?",
                                      (project_id, request_id)).fetchone()
                if previous:
                    if previous["rerun_of"] == task_id and previous["confirmation"] == confirmation:
                        return previous, False
                    raise ProjectError(409, "request_conflict", "提交标识对应不同重跑")
            preview = self.preview(project_id, task_id)
            versions = {c["case_id"]:c["case_version"] for c in preview["cases"]}
            data = TaskCreate(request_id=request_id, configuration_id=old["configuration_id"], name=old["name"],
                              mode="regression", headed=bool(old["headed"]), case_ids=list(versions),
                              versions=versions, confirmation=confirmation)
            return self.submit(project_id, data, task_id)
        data = TaskCreate(request_id=request_id, configuration_id=old["configuration_id"],
                          name=old["name"], page_limit=old["page_limit"], headed=bool(old["headed"]), mode=old["mode"])
        return self.submit(project_id, data, task_id)

    def claim(self):
        with self.connection() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM test_tasks WHERE state IN ('running','cancelling') LIMIT 1").fetchone():
                return None
            # A legacy claim authorized a conversation, never unattended execution.
            connection.execute("""UPDATE test_tasks SET state='awaiting_claim',updated_at=?
                WHERE state='queued' AND mode='goal_explore' AND id IN
                (SELECT task_id FROM goal_sessions WHERE json_extract(snapshot,'$.execution_protocol') IS NULL)""",
                (now(),))
            row = connection.execute("""SELECT t.* FROM test_tasks t LEFT JOIN goal_sessions g ON g.task_id=t.id
                WHERE t.state='queued' ORDER BY COALESCE(g.queued_at,t.created_at),t.id LIMIT 1""").fetchone()
            if row is None:
                return None
            timestamp = now()
            connection.execute("UPDATE test_tasks SET state='running',started_at=?,updated_at=? WHERE id=? AND state='queued'",
                               (timestamp, timestamp, row["id"]))
            return self.find(connection, row["project_id"], row["id"])

    def active(self):
        with self.connection() as connection:
            return list(connection.execute("SELECT * FROM test_tasks WHERE state IN ('running','cancelling')"))

    def cancel(self, project_id, task_id):
        with self.connection() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = self.find(connection, project_id, task_id)
            timestamp = now()
            if row["state"] in ("queued","awaiting_claim"):
                connection.execute("UPDATE test_tasks SET state='cancelled',result='unavailable',cancel_requested_at=?,"
                                   "updated_at=?,finished_at=? WHERE id=?", (timestamp, timestamp, timestamp, task_id))
            elif row["state"] == "running":
                connection.execute("UPDATE test_tasks SET state='cancelling',cancel_requested_at=?,updated_at=? WHERE id=?",
                                   (timestamp, timestamp, task_id))
            elif row["state"] not in ("cancelled", "cancelling"):
                raise ProjectError(409, "task_finished", "任务已经结束")
            return self.find(connection, project_id, task_id)

    def record_execution(self, task, identity, keys, run_path):
        with self.connection() as connection, connection:
            return connection.execute(
                """UPDATE test_tasks SET process_identity=?,workspace_key=?,runs_key=?,reports_key=?,run_path=?,updated_at=?
                   WHERE id=? AND state IN ('running','cancelling')""",
                (identity, keys["workspace"], keys["runs"], keys["reports"], run_path, now(), task["id"])).rowcount == 1

    def diagnostic(self, task, code, message):
        with self.connection() as connection, connection:
            connection.execute("UPDATE test_tasks SET diagnostic_code=?,diagnostic_message=?,updated_at=? "
                               "WHERE id=? AND state IN ('running','cancelling')", (code, message, now(), task["id"]))

    def finish(self, task, state, result="unavailable", code=None, message=None, manifest=None, exit_code=None):
        manifest = manifest or {}
        with self.connection() as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            row = self.find(connection, task["project_id"], task["id"])
            if row["state"] not in ACTIVE:
                return row
            if row["state"] == "cancelling":
                state, result, code, message = "cancelled", "unavailable", "cancelled", "任务已取消"
            timestamp = now()
            report = manifest.get("report_path")
            complete = state == "completed"
            connection.execute(
                """UPDATE test_tasks SET state=?,result=?,diagnostic_code=?,diagnostic_message=?,exit_code=?,
                finished_at=?,updated_at=?,actual_browser_channel=?,report_path=?,report_completeness=?,pages=?,issue_count=?,counts=?
                WHERE id=? AND state IN ('running','cancelling')""",
                (state, result, code, message, exit_code, timestamp, timestamp, manifest.get("browser_channel"),
                 report, ("complete" if complete else "partial") if report else None,
                 manifest.get("pages") if complete else None, manifest.get("issue_count") if complete else None,
                 json.dumps(manifest["counts"]) if manifest.get("counts") else None, task["id"]))
            if report and manifest.get("proof"):
                connection.execute("UPDATE goal_sessions SET proof=? WHERE task_id=?",
                                   (json.dumps(manifest["proof"]), task["id"]))
            if report and manifest.get("results_digest"):
                connection.execute("INSERT INTO regression_proofs VALUES(?,?)",
                                   (task["id"],manifest["results_digest"]))
            return self.find(connection, task["project_id"], task["id"])
