"""Report-linked, single-use defect submissions."""
import json
import os
from uuid import uuid4, UUID

from testpilot.defects.bug_draft import draft, source, finding
from testpilot.core.errors import OperationError, Rejected
from testpilot.core.assets import confined, digest
from .ports import DefectTarget


def save(path, value):
    temp = path.parent / uuid4().hex
    with temp.open("x", encoding="utf-8") as fh:
        json.dump(value, fh, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(temp, path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def images(folder, data):
    files = {}
    requested = data.get("attachments", [])
    if not isinstance(requested, list):
        raise OperationError("附件清单应为数组")
    for relative in requested:
        path = confined(folder, relative)
        if relative not in data["evidence"] or not path.is_file() or path.stat().st_nlink != 1:
            raise OperationError("附件必须是本次报告内独立的证据文件")
        if not 0 < path.stat().st_size <= 20 * 1024**2:
            raise OperationError("截图大小无效")
        content = path.read_bytes()
        if not content.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
            raise OperationError("仅支持 PNG 或 JPEG 截图")
        if path.name in files:
            raise OperationError("附件重名")
        files[path.name] = content
    return files


class Tracker:
    def __init__(self, ws, project, project_id, alias, mapping, gateway: DefectTarget):
        self.project_id = project_id
        self.ws, self.project = ws, project
        self.alias, self.mapping, self.gateway = alias, mapping, gateway
        self.target = gateway.identity(project_id)
        self.folder = confined(ws.local, gateway.namespace + "/" + digest(self.target)[:32])
        self.folder.mkdir(parents=True, mode=0o700, exist_ok=True)

    def check_project(self, data):
        if data.get("project_id", self.project_id) != self.project_id or data.get("project", self.project) != self.project:
            raise OperationError("发现与当前项目不符")

    def bindings(self):
        return self.gateway.bindings(self.ws.local, self.alias, self.mapping, self.target)

    def plan(self, data):
        self.check_project(data)
        bound = self.bindings()
        check = draft(self.ws, self.project, data)
        if check["missing"]:
            raise OperationError("待核实，缺少 " + ", ".join(check["missing"]))
        folder = source(self.ws, self.project, data["report"])
        files = images(folder, data)
        fields, column = self.gateway.prepare(self.mapping, bound, data, files)
        origin = [folder.name.casefold(), folder.parent.name, data["case"]]
        snapshot = dict(target=self.target, alias=self.alias, project=self.project,
                        application=self.gateway.application, mapping=digest([self.mapping, bound]),
                        finding=digest(origin)[:32], draft=data, fields=fields,
                        evidence={name: digest(confined(folder, name).read_bytes())
                                  for name in data["evidence"] + [data["source"]]},
                        attachments={name: digest(content) for name, content in files.items()},
                        column=column)
        return snapshot, files

    def preview(self, data):
        snapshot, _ = self.plan(data)
        key = str(uuid4())
        save(self.folder / (key + ".json"), snapshot)
        return dict(preview=key, table=self.gateway.table_name, alias=self.alias,
                    report=data["report"], case=data["case"], fields=snapshot["fields"],
                    attachments=list(snapshot["attachments"]), note="未映射列沿用表默认值，确认后可能触发通知")

    def submit(self, key, resume=False):
        if str(UUID(key)) != key:
            raise OperationError("无效预览编号")
        snapshot = read(self.folder / (key + ".json"))
        current, files = self.plan(snapshot["draft"])
        if snapshot != current:
            raise OperationError("目标、映射、内容或证据变化，请重新预览")
        receipt = self.folder / (current["finding"] + ".receipt")
        if resume:
            previous = read(receipt)
            if previous["status"] != "rejected" or previous["preview"] == key:
                raise OperationError("仅明确拒绝后允许重新预览恢复")
            try:
                with (self.folder / (previous["preview"] + ".rejected")).open("x", encoding="utf-8") as fh:
                    json.dump(previous, fh)
            except FileExistsError:
                raise OperationError("回执已被占用") from None
        else:
            try:
                receipt.touch(exist_ok=False)
            except FileExistsError:
                raise OperationError("发现已占用，请查看回执 " + current["finding"]) from None
        state = dict(preview=key, finding=current["finding"], report=current["draft"]["report"],
                     case=current["draft"]["case"], status="uploading", uploads={})
        if resume:
            old = read(self.folder / (previous["preview"] + ".json"))
            if old["attachments"] == current["attachments"]:
                state["uploads"] = previous["uploads"]
        def persist():
            save(receipt, state)
        persist()
        fields = current["fields"].copy()
        try:
            if files:
                fields[current["column"]] = self.gateway.upload_files(files, state["uploads"], persist)
            state.update(status="unknown", fields=fields)
            persist()
            record = self.gateway.create(fields)
        except Rejected:
            state.update(status="rejected")
            persist()
            raise
        except (OperationError, KeyboardInterrupt, OSError) as exc:
            detail = str(exc) if isinstance(exc, OperationError) else "操作中断"
            raise OperationError(f"{detail}，结果待核实，禁止重发 " + current["finding"]) from None
        state.update(status="pending", record_id=record)
        persist()
        return self.verify(receipt, state)

    def verify(self, receipt, state):
        try:
            remote = self.gateway.read(state["record_id"])
            if all(self.gateway.equivalent(value, remote.get(name)) for name, value in state["fields"].items()):
                state.update(status="verified")
                save(receipt, state)
        except (OperationError, KeyError, TypeError, AttributeError):
            pass
        return summary(state)

    def candidates(self, data):
        self.check_project(data)
        bound = self.bindings()
        rule = self.gateway.title_rule(self.mapping)
        if not rule:
            return {"checked": False, "reason": "未配置标题"}
        try:
            hits = self.gateway.search(bound[rule["id"]]["name"], data["title"])
        except OperationError as error:
            return {"checked": False, "reason": str(error)}
        return {"checked": True, "reason": "同表标题包含草稿标题",
                "records": [item["record_id"] for item in hits]}

    def link(self, key, record):
        if str(UUID(key)) != key:
            raise OperationError("预览编号无效")
        snapshot = read(self.folder / (key + ".json"))
        data = snapshot["draft"]
        if self.plan(data)[0] != snapshot:
            raise OperationError("来源已变化")
        remote = self.gateway.read(record)
        if not isinstance(remote, dict):
            raise OperationError("无法核对目标记录")
        receipt = self.folder / (snapshot["finding"] + ".receipt")
        try:
            receipt.touch(exist_ok=False)
        except FileExistsError:
            prior = read(receipt)
            if prior.get("status") != "unknown" or prior["preview"] != key or not all(
                    self.gateway.equivalent(value, remote.get(name)) for name, value in prior["fields"].items()):
                raise OperationError("已有回执或未确认的记录内容不符")
        state = dict(preview=key, finding=snapshot["finding"], report=data["report"],
                     case=data["case"], status="linked", record_id=record)
        save(receipt, state)
        return summary(state)

    def status_rule(self):
        return self.gateway.status_rule(self.mapping)

    def retest_plan(self, record, data):
        self.check_project(data)
        bound = self.bindings()
        rule = self.status_rule()
        if not rule:
            raise OperationError("未配置状态映射")
        links = self.show(record)
        if not any(r.get("record_id") == record and r["status"] in ("linked", "verified")
                   and r["finding"] == data.get("origin") for r in links):
            raise OperationError("缺少已核实的原始关联")
        folder = source(self.ws, self.project, data["report"])
        if any(source(self.ws, self.project, r["report"]) == folder for r in links):
            raise OperationError("需要独立复测报告")
        outcome = finding(folder, data["source"], data["case"])
        result = {"passed": "passed", "matched": "passed", "failed": "failed",
                  "mismatch": "failed"}.get(outcome)
        if not result or not data.get("evidence") or data.get("category") != "business":
            raise OperationError("复测受阻、跳过或证据不足")
        evidence = {item: digest(confined(folder, item).read_bytes())
                    for item in data["evidence"] + [data["source"]]}
        name = bound[rule["id"]]["name"]
        old = self.gateway.read(record).get(name)
        proposed = rule["options"].get(result)
        if self.gateway.reverse(rule, old) != "ready" or not proposed:
            raise OperationError("状态未映射或不处于待测试阶段")
        return dict(record_id=record, field=name, old=old, proposed=proposed,
                    target=self.target, application=self.gateway.application,
                    mapping=digest([self.alias, self.mapping, bound]), draft=data, evidence=evidence)

    def retest(self, record, data):
        plan = self.retest_plan(record, data)
        key = str(uuid4())
        save(self.folder / (key + ".retest"), plan)
        return dict(preview=key, record_id=record, old=plan["old"], proposed=plan["proposed"],
                    report=data["report"], evidence=data["evidence"])

    def confirm_retest(self, key):
        if str(UUID(key)) != key:
            raise OperationError("复测编号无效")
        plan = read(self.folder / (key + ".retest"))
        record, data = plan["record_id"], plan["draft"]
        current = self.retest_plan(record, data)
        if plan != current:
            raise OperationError("复测证据或状态已变化")
        operation = digest([record, data["report"], data["case"]])[:32]
        path = self.folder / (operation + ".update")
        try:
            path.touch(exist_ok=False)
        except FileExistsError:
            raise OperationError("复测已占用，请核对状态，禁止重复写入") from None
        state = dict(record_id=record, preview=key, report=data["report"], case=data["case"],
                     proposed=plan["proposed"], old=plan["old"], status="unknown")
        save(path, state)
        name = plan["field"]
        try:
            self.gateway.update(record, {name: plan["proposed"]})
        except Rejected:
            state["status"] = "rejected"
            save(path, state)
            raise
        except (OperationError, OSError, KeyboardInterrupt):
            raise OperationError("更新结果未知，请人工核对，禁止重发") from None
        state["status"] = "pending"
        save(path, state)
        try:
            if self.gateway.read(record).get(name) == plan["proposed"]:
                state["status"] = "verified"
                save(path, state)
        except OperationError:
            pass
        return state

    def show(self, key):
        results = []
        for path in self.folder.glob("*.receipt"):
            if not path.stat().st_size:
                continue
            state = read(path)
            if key in (state["finding"], state["report"], state.get("record_id"), state["preview"]):
                if state["status"] == "pending":
                    results.append(self.verify(path, state))
                else:
                    results.append(summary(state))
        if not results:
            raise OperationError("找不到本目标的回执")
        rule = self.status_rule()
        if rule:
            name = self.bindings()[rule["id"]]["name"]
            for result in results:
                if result["status"] in ("verified", "linked"):
                    try:
                        result["remote_status"] = self.gateway.reverse(rule, self.gateway.read(result["record_id"]).get(name)) or "未映射"
                    except OperationError:
                        result["remote_status"] = "无法查询"
        return results


def summary(state):
    return {k: state[k] for k in ("finding", "report", "case", "status", "record_id", "preview") if k in state}
