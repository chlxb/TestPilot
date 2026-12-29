import hashlib
from app.adapters.engine.regression import selection_message, regression_manifest
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import time
import xml.etree.ElementTree as ET

from app.adapters.engine.workspace import EngineAdapter, EngineWorkspace
from app.adapters.engine.process import ManagedProcess
from app.core.errors import ProjectError


def fingerprint(path):
    return hashlib.sha256(os.path.normcase(str(Path(path).resolve())).encode()).hexdigest()


def workspace_keys(workspace: EngineWorkspace):
    paths = {key: fingerprint(value) for key, value in workspace.paths.items()}
    return {"workspace": hashlib.sha256(json.dumps(paths, sort_keys=True).encode()).hexdigest(),
            "runs": paths["runs"], "reports": paths["reports"]}


def safe_path(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or "\\" in relative or "\0" in relative:
        raise ValueError("非法资产路径")
    parts = PurePosixPath(relative)
    if parts.is_absolute() or not parts.parts or any(part in ("..", ".") or ":" in part for part in parts.parts):
        raise ValueError("非法资产路径")
    path = root
    for part in parts.parts:
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise ValueError("资产路径包含链接")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("非法资产路径")
    return path


def run_path(task):
    directory = "explore" if task["mode"] == "goal_explore" else task["mode"]
    return f'{task["project_code"]}/{directory}/run-{task["id"]}'


def report_path_valid(task, relative):
    mode = task["mode"]
    folder = {"goal_explore":"explore/entry", "explore":"explore/entry", "regression":"regression/selected"}[mode]
    directory, suffix = folder.split("/")
    return isinstance(relative, str) and bool(re.fullmatch(
        re.escape(task["project_code"]) + "/" + directory + r"/\d{8}-\d{6}_" + suffix +
        r"(?:_[2-9]|_[1-9]\d+)?", relative))


def verify_report_identity(task, report: Path, relative: str):
    path = safe_path(report, ".testpilot-execution.json")
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("报告归属无效")
    identity = json.loads(path.read_text(encoding="utf-8"))
    expected = {"version": protocol(task), "execution_id": task["id"], "project": task["project_code"],
                "configuration_id": task["configuration_id"], "mode": task["mode"], "report_path": relative}
    if identity != expected:
        raise ValueError("报告归属与任务不一致")


def protocol(task):
    return {"regression":2, "explore":1, "goal_explore":3}[task["mode"]]


class ExecutionAdapter:
    def __init__(self, engine: EngineAdapter):
        self.engine = engine

    def prepare(self, task, timeout):
        deadline = time.monotonic() + timeout
        engine = EngineAdapter(self.engine.root, min(timeout, self.engine.timeout))
        workspace = engine.checked_workspace()
        if task["auth_mode"] == "storage_state":
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProjectError(503, "timeout", "任务执行超时")
            engine.timeout = min(remaining, self.engine.timeout)
            state = engine.auth_status(task["project_code"], task["configuration_id"], workspace)
            if state != "available":
                raise ProjectError(409, "auth_state", "配置登录态缺失或无效")
        return workspace

    def launch(self, task, workspace):
        scope = ["--selection"] if task["mode"] == "regression" else ["--limit", str(task["page_limit"])]
        mode = task["mode"]
        if mode == "goal_explore":
            scope = ["--goal-session"]
            mode = "explore"
        args = [mode, task["project_code"], "--project-id", task["project_id"],
                "--configuration-id", task["configuration_id"], "--execution-id", task["id"], "--wait-start",
                "--url", task["url"], *scope,
                "--auth" if task["auth_mode"] == "storage_state" else "--no-auth", *workspace.arguments()]
        if task["headed"]:
            args.append("--headed")
        if task["browser_channel"] != "default":
            args.extend(["--channel", task["browser_channel"]])
        process = ManagedProcess([str(self.engine.python), "-m", "testpilot", *args],
                              self.engine.root, self.engine.environment(), task["id"])

        if task["mode"] == "regression":
            process.selection = selection_message(task)
        if task["mode"] == "goal_explore":
            goal = task["goal"]
            process.selection = {k:goal[k] for k in ("url","identity","auth_actions","grant")}
            process.selection.update(targets=[i for i,v in enumerate(goal["objective"].splitlines()) if v.strip()],
                                     version=3,task=task["id"],project=task["project_code"],
                                     project_id=task["project_id"],configuration_id=task["configuration_id"],
                                     snapshot=goal["version"])
        return process

    def read_manifest(self, task, workspace, exit_code=None):
        try:
            path = safe_path(Path(workspace.paths["runs"]), run_path(task) + "/execution.json")
            if not stat.S_ISREG(path.stat().st_mode):
                raise ValueError
            data = json.loads(path.read_text(encoding="utf-8"))
            expected = (protocol(task), task["id"], task["project_code"],
                        task["configuration_id"], task["mode"], run_path(task))
            if tuple(data.get(key) for key in ("version", "execution_id", "project", "configuration_id", "mode", "run_path")) != expected:
                raise ValueError
            relative = data.get("report_path")
            if not report_path_valid(task, relative):
                raise ValueError
            report = safe_path(Path(workspace.paths["reports"]), relative)
            if not report.is_dir() or data.get("phase") not in ("running", "finished", "failed"):
                raise ValueError
            verify_report_identity(task, report, relative)
            projected = {key: data.get(key) for key in ("phase", "browser_channel", "report_path", "exit_code",
                                                       "result", "pages", "issue_count")}
            if not isinstance(projected["browser_channel"], str) or not re.fullmatch(r"[a-z0-9_-]+", projected["browser_channel"]):
                raise ValueError
            if task["browser_channel"] != "default" and projected["browser_channel"] != task["browser_channel"]:
                raise ValueError
            if task["mode"] == "goal_explore":
                return goal_manifest(task,data,report,projected,exit_code)
            if task["mode"] == "regression":
                return regression_manifest(task, data, report, projected, exit_code, safe_path)
            if projected["phase"] == "finished":
                result = projected["result"]
                expected_exit = {"no_findings": 0, "findings": 1}.get(result)
                if expected_exit is None or projected["exit_code"] != expected_exit or (
                        exit_code is not None and exit_code != expected_exit):
                    projected["phase"] = "failed"
                if (type(projected["pages"]) is not int or not 1 <= projected["pages"] <= task["page_limit"]
                        or type(projected["issue_count"]) is not int or projected["issue_count"] < 0
                        or (result == "no_findings" and projected["issue_count"] != 0)
                        or (result == "findings" and projected["issue_count"] == 0)):
                    projected["phase"] = "failed"
                try:
                    observed = json.loads(safe_path(report, "explore.json").read_text(encoding="utf-8"))
                    pages = observed["pages"]
                    if (observed.get("collection_complete") is not True or not isinstance(pages, list)
                            or len(pages) != projected["pages"]
                            or any(not isinstance(page.get("issues"), list) for page in pages)
                            or sum(len(page["issues"]) for page in pages) != projected["issue_count"]
                            or not safe_path(report, "report.html").stat().st_size):
                        projected["phase"] = "failed"
                    ET.parse(safe_path(report, "results.xml"))
                except (OSError, ValueError, TypeError, KeyError, AttributeError, ET.ParseError):
                    projected["phase"] = "failed"
            return projected
        except FileNotFoundError:
            return None
        except (ValueError, OSError, TypeError, AttributeError, KeyError, IndexError, ET.ParseError):
            raise ProjectError(503, "engine_protocol_error", "引擎执行清单无效") from None

from hashlib import sha256


def evidence_file(report, name, digest):
    path = safe_path(report,name)
    if not stat.S_ISREG(path.stat().st_mode) or path.stat().st_size > 2_000_000:
        raise ValueError("步骤大小异常")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError("步骤摘要不符")
    return json.loads(raw)


def observation(workspace,task,index):
    try:
        root = Path(workspace.paths["runs"])
        data = json.loads(safe_path(root, run_path(task)+"/execution.json").read_bytes())
        if (data["execution_id"]!=task["id"] or data["snapshot"]!=task["goal"]["version"]
                or data["version"]!=3 or not report_path_valid(task,data["report_path"])):
            raise ValueError
        digest = data["evidence"].get(str(index))
        if not digest:
            return None
        report = safe_path(Path(workspace.paths["reports"]),data["report_path"])
        verify_report_identity(task,report,data["report_path"])
        step = evidence_file(report,f"step-{index}.json",digest)
        if step["seq"] != index:
            raise ValueError
        return step
    except FileNotFoundError:
        return None


def goal_manifest(task,data,report,info,exit_code):
    if data["snapshot"]!=task["goal"]["version"]:
        raise ValueError("目标快照版本不符")
    info["proof"] = {k:data.get(k) for k in ("snapshot","digest","evidence","operations","elapsed","stop","case_digest")}
    if info["phase"]=="finished":
        doc = evidence_file(report,"goal.json",data["digest"])
        if (exit_code not in (None,0) or info["exit_code"]!=0 or doc["task"]!=task["id"]
                or doc["snapshot"]!=data["snapshot"]):
            raise ValueError("结论无效")
        values = doc["scenarios"]
        if not isinstance(values,list) or not values or len({s["id"] for s in values})!=len(values):
            raise ValueError("场景标识无效")
        counts = {k:sum(s["outcome"]==k for s in values)
                  for k in ("matched","mismatch","pending","blocked","uncovered")}
        if (sum(counts.values())!=len(values) or counts!=data["counts"] or counts!=doc["counts"]
                or data["stop"]!=doc["stop"] or "0" not in data["evidence"]):
            raise ValueError("场景统计冲突")
        for seq in range(len(data["evidence"])):
            item = evidence_file(report,f"step-{seq}.json",data["evidence"][str(seq)])
            if item["seq"]!=seq:
                raise ValueError("步骤归属冲突")
        for item in values:
            if item["outcome"] in ("matched","mismatch") and (not item.get("evidence") or
                    any(str(k) not in data["evidence"] for k in item["evidence"])):
                raise ValueError("执行证据不足")
        info["counts"] = counts
    return info
