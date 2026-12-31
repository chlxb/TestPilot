import json
import logging
import secrets
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone

from app.adapters.engine.decisions import Disconnected, ProviderFactory, TurnError, default_provider
from app.adapters.engine.execution import ExecutionAdapter, observation, workspace_keys, run_path
from app.adapters.engine.process import recover_stopped
from app.core.errors import ProjectError
from app.repositories.database import SCHEMA_VERSION
from app.repositories import goal

logger = logging.getLogger(__name__)


class TaskWorker:
    def __init__(self, repository, engine, timeout, *, provider_factory: ProviderFactory = default_provider):
        self.provider_factory = provider_factory
        self.repository = repository
        self.adapter = ExecutionAdapter(engine)
        self.timeout = timeout
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.guard = threading.Lock()
        self.thread = None

    def startup(self):
        # A new database is initialized only by business API requests.
        if self.repository.database_path.is_file():
            try:
                with sqlite3.connect(self.repository.database_path) as connection:
                    version = connection.execute("PRAGMA user_version").fetchone()[0]
                if 3 <= version <= SCHEMA_VERSION:
                    self.start()
            except sqlite3.Error:
                logger.warning("任务数据库暂不可读")

    def start(self):
        with self.guard:
            if self.thread is None or not self.thread.is_alive():
                self.stop_event.clear()
                self.thread = threading.Thread(target=self.loop, daemon=True, name="testpilot-task-worker")
                self.thread.start()
        self.wake.set()

    def stop(self):
        self.stop_event.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout=35)

    def loop(self):
        while not self.stop_event.is_set():
            try:
                active = self.repository.active()
                if active:
                    for task in active:
                        self.recover(task)
                else:
                    task = self.repository.claim()
                    if task:
                        self.execute(task)
                        continue
            except Exception:
                logger.warning("任务工作器操作失败，将重新检查队列")
            self.wake.wait(.3)
            self.wake.clear()

    def recover(self, task):
        if task["mode"] in ("regression","goal_explore"):
            task = self.repository.details(task)
        try:
            stopped = recover_stopped(task["process_identity"], task["id"])
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError):
            stopped = False
        if not stopped:
            self.repository.diagnostic(task, "recovering", "正在确认上次执行进程已停止")
            return
        manifest = None
        try:
            workspace = self.adapter.engine.checked_workspace()
            keys = workspace_keys(workspace)
            if keys["runs"] == task["runs_key"] and keys["reports"] == task["reports_key"]:
                manifest = self.adapter.read_manifest(task, workspace)
        except ProjectError:
            pass
        if manifest and manifest["phase"] == "finished":
            self.repository.finish(task, "completed", manifest["result"], manifest=manifest, exit_code=manifest["exit_code"])
        else:
            self.repository.finish(task, "interrupted", code="interrupted", message="上次测试执行中断",
                                   manifest=manifest)

    def execute(self, task):
        explorer = None
        process = None
        workspace = None
        manifest = None
        exit_code = None
        state, result, code, message = "failed", "unavailable", "engine_failed", "测试引擎执行失败"
        started_at = datetime.fromisoformat(task["started_at"])
        remaining = self.timeout - (datetime.now(timezone.utc) - started_at).total_seconds()
        deadline = time.monotonic() + remaining
        try:
            if remaining <= 0 and task["mode"] != "goal_explore":
                raise ProjectError(503, "timeout", "任务执行超时")
            if task["mode"] == "regression":
                task = self.repository.details(task)
                self.repository.revalidate(task)
            if task["mode"] == "goal_explore":
                task = self.repository.details(task)
                deadline = time.monotonic() + self.timeout
                task["goal_step"] = 0
                explorer = self.provider_factory(self.adapter.engine.root)
                explorer.check_login()
                task["session_key"] = secrets.token_hex(32)
                goal.bind(self.repository, task["project_id"], task["id"], task["goal"]["version"], task["session_key"])
            workspace = self.adapter.prepare(task, deadline - time.monotonic())
            if time.monotonic() >= deadline:
                raise ProjectError(503, "timeout", "任务执行超时")
            current = self.repository.get(task["project_id"], task["id"])
            if self.stop_event.is_set() or current["state"] == "cancelling":
                self.repository.finish(task, "interrupted", code="interrupted", message="执行启动前中止")
                return
            process = self.adapter.launch(task, workspace)
            identity = json.dumps(process.identity)
            if not self.repository.record_execution(task, identity, workspace_keys(workspace), run_path(task)):
                raise ProjectError(409, "task_state", "任务状态已改变")
            current = self.repository.get(task["project_id"], task["id"])
            if current["state"] == "running" and not self.stop_event.is_set():
                process.permit()
            if explorer:
                deadline = float("inf")  # Goal runtime is bounded by per-response liveness checks only.
            while True:
                current = self.repository.get(task["project_id"], task["id"])
                exit_code = process.poll()
                if current["state"] == "cancelling":
                    state, code, message = "cancelled", "cancelled", "任务已取消"
                    break
                if self.stop_event.is_set():
                    state, code, message = "interrupted", "interrupted", "后端停止，任务中断"
                    break
                if exit_code is not None:
                    manifest = self.adapter.read_manifest(task, workspace, exit_code)
                    if manifest and manifest["phase"] == "finished":
                        state, result, code, message = "completed", manifest["result"], None, None
                    elif manifest is None:
                        code, message = "engine_protocol_error", "引擎未返回有效执行清单"
                    break
                if time.monotonic() >= deadline:
                    code, message = "timeout", "任务执行超时"
                    break
                if explorer:
                    self.advance(task, process, workspace, explorer)
                time.sleep(.1)
        except ProjectError as error:
            if error.detail["code"] == "goal_lost" or (task.get("history") and isinstance(error, TurnError)):
                state = "interrupted"
            code, message = error.detail["code"], error.detail["message"]
            if time.monotonic() >= deadline:
                code, message = "timeout", "任务执行超时"
        except Exception as error:
            logger.warning("任务执行异常 %s %s", task["id"], type(error).__name__)
            code, message = "engine_failed", "引擎执行异常"
        finally:
            self._finalize(task, process, explorer, workspace, manifest, exit_code, state, result, code, message)

    def _finalize(self, task, process, explorer, workspace, manifest, exit_code, state, result, code, message):
        # Keep the serial slot occupied until the previous process group has
        # stopped. The loop resumes recovery for identities still in doubt.
        if explorer:
            try:
                explorer.close()
            except (ProjectError, OSError, subprocess.SubprocessError):
                self.repository.diagnostic(task, "recovering", "正在确认探索会话退出")
                if process:
                    process.terminate()
                    process.close()
                return
        if process:
            try:
                while not process.stopped():
                    if process.terminate():
                        break
                    self.repository.diagnostic(task, "recovering", "正在确认测试进程已停止")
                    if self.stop_event.is_set():
                        return
                    time.sleep(.2)
                exit_code = process.poll()
            except (OSError, RuntimeError, subprocess.SubprocessError):
                self.repository.diagnostic(task, "recovering", "测试进程终止结果待确认")
                return
            finally:
                process.close()
            if manifest is None and workspace:
                try:
                    manifest = self.adapter.read_manifest(task, workspace, exit_code)
                except ProjectError:
                    pass
        self.repository.finish(task, state, result, code, message, manifest, exit_code)

    def advance(self, task, process, workspace, explorer):
        if task.get("sealing"):
            if time.monotonic() - task["waiting_since"] > 45:
                raise ProjectError(503, "goal_lost", "引擎封存超时，已保留部分证据")
            return
        index = task["goal_step"]
        if index is not None:
            step = observation(workspace,task,index)
            if step is None:
                if time.monotonic() - task.setdefault("waiting_since", time.monotonic()) > 45:
                    raise ProjectError(503, "goal_lost", "浏览器响应超时，已保留本次可用证据")
                return
            goal.dispatch(self.repository,task,step)
            task["goal_step"] = None
            task.pop("waiting_since", None)
            if "path" in step["observation"]:
                task["page"] = step
                task.setdefault("observations", []).append({
                    "seq":index, "path":step["observation"]["path"],
                    "text":step["observation"].get("text","")[:500]
                })
            return
        auth = (self.repository, task["project_id"], task["id"], task["goal"]["version"], task["session_key"])
        if not task.get("decisions") and explorer.active is None:
            progress = goal.progress(*auth)
            context = {
                "goal": {k:v for k,v in task["goal"].items() if k not in ("live","plan","version")},
                "seq": progress["next_seq"], "latest": progress["observation"],
                "page": task.get("page"), "scenarios": progress["scenarios"],
                "history": task.get("history", [])[-30:], "observations": task.get("observations", [])[-15:], "validation": task.get("validation")
            }

            def record(identity):
                return self.repository.record_execution(task, json.dumps(dict(process.identity,agent=identity)),
                                                        workspace_keys(workspace), run_path(task))
            explorer.start({"id": task["id"]}, context, record)
            return
        if not task.get("decisions"):
            try:
                result = explorer.poll()
            except ProjectError as error:
                # Retry only a decision that produced no event. A browser
                # action with an uncertain response must never be repeated.
                if not isinstance(error, Disconnected) or task.get("reconnecting"):
                    raise
                explorer.close()
                task["reconnecting"] = True
                self.repository.diagnostic(task, "reconnecting", "决策服务连接中断，正在重新连接")
                return
            if result is None:
                return
            if task.pop("reconnecting", False):
                self.repository.diagnostic(task, None, None)
            if not isinstance(result, list) or not result or not all(isinstance(c, dict) for c in result):
                raise TurnError(503, "skill_protocol", "探索决策格式无效")
            task["decisions"] = result
        command = task["decisions"].pop(0)
        seq = goal.progress(*auth)["next_seq"]
        try:
            goal.event(*auth,seq,command)
        except ProjectError as error:
            if error.status != 422:
                raise
            # Compare rejected responses privately. Do not put invalid payloads
            # containing credentials back into the next prompt.
            if task.get("invalid") == command:
                raise ProjectError(503, "skill_invalid", "Skill 重复返回无效动作，" + error.detail["message"]) from None
            task.pop("decisions", None)
            task["invalid"] = command
            self.repository.diagnostic(task, "decision_check", "正在核对 Agent 的操作回执，" + error.detail["message"])
            task["validation"] = {"error":error.detail["message"]}
            if error.detail["code"] != "goal_event":
                task["validation"]["command"] = command
            return
        if task.pop("validation", None):
            self.repository.diagnostic(task, None, None)
        task.pop("invalid",None)
        request = goal.dispatch(self.repository,task,None)
        if request:
            process.send_goal(request)
            task["goal_step"] = request["seq"]
            if command["op"] == "finish":
                task["sealing"] = True
            task["waiting_since"] = time.monotonic()
            task.setdefault("history", []).append({"seq":seq, "op":command["op"], "ref":command.get("ref")})
