from app.repositories.case import CaseRepository
from app.adapters.engine.cases import case_directory, read_candidates, verified_checks
from app.core.errors import ProjectError


class CaseService:
    def __init__(self, projects, tasks, engine):
        self.repo = CaseRepository(projects.database_path)
        self.projects = projects
        self.tasks = tasks
        self.engine = engine

    def bind(self, pid, cid, data):
        item = self.detail(pid, cid)
        if not item["case_id"] or item["state"] != "approved":
            raise ProjectError(409, "case_not_approved", "请先通过正式评审")
        choices = verified_checks(self.engine, self.projects.get(pid))
        check = choices.get(item["case_id"])
        if not check or check["verification_id"] != data.verification_id:
            raise ProjectError(409, "verification_missing", "没有与本次选择匹配的验证，请重新验证")
        return self.repo.bind(pid, cid, data.case_version, check)

    def detail(self, project_id, cid):
        case = next((item for item in self.repo.list(project_id) if item["id"] == cid), None)
        if not case:
            raise ProjectError(404, "case_missing", "找不到用例")
        return case | {"history": self.repo.history(project_id, cid)}

    def list(self, project_id, q="", module=None, types=(), state=None):
        result = self.sync(project_id)
        def matches(item):
            return ((not state or item["state"] == state)
                    and (not module or item["module"] == module)
                    and (not types or set(types).intersection(item["types"]))
                    and any(q.strip().casefold() in item[k].casefold() for k in
                            ("title", "steps", "path", "expected", "task_name", "module")))
        result["items"] = [item for item in result["items"] if matches(item)]
        items = result["items"]
        verified = {}
        if any(item["case_id"] for item in items):
            try:
                verified = verified_checks(self.engine, self.projects.get(project_id))
            except ProjectError as exc:
                result["warning"] = exc.detail["message"]
        for item in items:
            record = verified.get(item["case_id"])
            if record and record["revision"] != item["revision"]:
                record = None
            item["available_check"] = record
            item["executable"] = bool(record and item["binding"] == record)
            if item["executable"]:
                item["unavailable_reason"] = ""
            elif not item["case_id"]:
                item["unavailable_reason"] = "尚未通过评审"
            elif item["binding"]:
                item["unavailable_reason"] = "检查已失效，请核对脚本并重新验证关联"
            elif record:
                item["unavailable_reason"] = "检查已验证，等待确认关联"
            else:
                item["unavailable_reason"] = "待关联，请先独立验证对应修订的脚本"
        return result

    def sync(self, project_id):
        project = self.projects.get(project_id)
        if project is None:
            raise ProjectError(404, "project_not_found", "项目不存在")
        tasks = [task for task in self.tasks.list(project_id, reports_only=True) if task["state"] == "completed" and task["mode"] in ("explore","goal_explore")]
        if not tasks:
            return {"items": [], "invalid_files": 0}
        try:
            workspace = self.engine.checked_workspace()
        except ProjectError:
            items = self.repo.list(project_id)
            if not items:
                raise
            return {"items": items, "invalid_files": 0, "warning": "引擎不可用，正在显示已登记的用例"}
        directory = case_directory(workspace, project)
        sources = []
        invalid = 0
        for task in tasks:
            try:
                if task["mode"] == "goal_explore":
                    from app.repositories.goal import proof
                    from app.services.report import ReportService
                    detail = ReportService(self.tasks,self.engine).detail(project_id,task["id"])
                    if not detail.get("goal",{}).get("verified"):
                        raise ValueError("证据暂不可用")
                    task = dict(task,goal_digest=proof(self.tasks,task["id"])["case_digest"])
                entries = read_candidates(directory, task)
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                invalid += 1
                continue
            sources.append((task, entries))
        if sources:
            self.repo.register(project_id, reversed(sources))
        return {"items": self.repo.list(project_id), "invalid_files": invalid}
