from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess

from app.core.errors import ProjectError


PATH_FLAGS = {"workspace": "--workspace", "projects": "--projects-dir", "reports": "--reports-dir",
              "runs": "--runs-dir", "local": "--local-dir"}


@dataclass(frozen=True)
class EngineWorkspace:
    paths: dict[str, str]

    @property
    def projects(self) -> str:
        return self.paths["projects"]

    def arguments(self) -> list[str]:
        args = []
        for key, flag in PATH_FLAGS.items():
            args.extend([flag, self.paths[key]])
        return args


class EngineAdapter:
    def __init__(self, root: Path, timeout: float = 30):
        self.root = root
        self.timeout = timeout
        self.python = root / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")

    def environment(self):
        env = os.environ.copy()
        for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
            env.pop(key, None)
        env["PYTHONIOENCODING"] = "utf-8"
        return env

    def _call(self, args: list[str]) -> dict:
        env = self.environment()
        try:
            result = subprocess.run([str(self.python), "-m", "testpilot", *args], cwd=self.root, env=env,
                                    capture_output=True, encoding="utf-8", timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            raise ProjectError(503, "engine_timeout", "引擎响应超时，请稍后重试") from exc
        except (OSError, UnicodeError) as exc:
            raise ProjectError(503, "engine_unavailable", "无法调用独立测试引擎，请检查引擎安装") from exc
        try:
            payload = json.loads(result.stdout)
            if not isinstance(payload, dict) or payload.get("status") not in ("ok", "error"):
                raise ValueError
            if (result.returncode == 0) != (payload["status"] == "ok"):
                raise ValueError
            errors = payload.get("errors")
            if not isinstance(errors, list) or (payload["status"] == "ok" and errors):
                raise ValueError
            if payload["status"] == "error" and (not errors or not all(isinstance(item, dict) for item in errors)):
                raise ValueError
        except (ValueError, TypeError) as exc:
            raise ProjectError(503, "engine_protocol_error", "引擎返回了无效的响应，请检查引擎版本") from exc
        return payload

    @staticmethod
    def _workspace(payload: dict) -> EngineWorkspace:
        paths = {key: payload.get(key) for key in PATH_FLAGS}
        if not all(isinstance(path, str) and "\0" not in path and Path(path).is_absolute() for path in paths.values()):
            raise ProjectError(503, "workspace_error", "无法获取有效工作空间，请检查引擎路径配置")
        return EngineWorkspace(paths)

    @staticmethod
    def _require_ok(payload: dict) -> None:
        if payload["status"] == "ok":
            return
        error = payload["errors"][0]
        if error.get("code") == "project_conflict":
            raise ProjectError(409, "asset_conflict", "项目目录或子目录存在冲突，请检查已有资产后重试", "code")
        raise ProjectError(503, "workspace_error", "引擎工作空间或项目目录初始化失败，请检查路径和权限后重试")

    def checked_workspace(self) -> EngineWorkspace:
        payload = self._call(["workspace", "check", "--json"])
        self._require_ok(payload)
        return self._workspace(payload)

    def workspace(self) -> EngineWorkspace:
        payload = self._call(["workspace", "check", "--json"])
        workspace = self._workspace(payload)
        if payload["status"] == "error":
            initialized = self._call(["workspace", "init", "--json", *workspace.arguments()])
            self._require_ok(initialized)
            if self._workspace(initialized) != workspace:
                raise ProjectError(503, "engine_protocol_error", "初始化结果与工作空间配置不一致")
            checked = self._call(["workspace", "check", "--json", *workspace.arguments()])
            self._require_ok(checked)
            if self._workspace(checked) != workspace:
                raise ProjectError(503, "engine_protocol_error", "工作空间检查结果不一致")
        return workspace

    def init_project(self, workspace: EngineWorkspace, code: str, project_id: str) -> None:
        payload = self._call(["project", "init", code, "--project-id", project_id, "--json", *workspace.arguments()])
        self._require_ok(payload)
        if (payload.get("project_id"), payload.get("project"), payload.get("projects"), payload.get("asset_path")) != (
                project_id, code, workspace.projects, code):
            raise ProjectError(503, "engine_protocol_error", "项目初始化结果与请求不一致")

    def auth_status(self, code: str, configuration_id: str, workspace: EngineWorkspace | None = None) -> str:
        args = ["auth", "status", code, "--configuration-id", configuration_id, "--json"]
        if workspace:
            args.extend(workspace.arguments())
        payload = self._call(args)
        self._require_ok(payload)
        expected = (code, configuration_id, f"{code}/{configuration_id}/state.json")
        if (payload.get("project"), payload.get("configuration_id"), payload.get("asset_path")) != expected:
            raise ProjectError(503, "engine_protocol_error", "登录态查询结果与配置不一致")
        status = payload.get("auth_state")
        if status not in ("available", "missing", "invalid"):
            raise ProjectError(503, "engine_protocol_error", "引擎返回了无效的登录态状态")
        return status
