"""Resolve and manage engine asset locations without depending on the working directory."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tempfile
from uuid import UUID

from .config import Config, ConfigError, PATH_OPTIONS


class ProjectInitError(ConfigError):
    def __init__(self, field: str, reason: str, code: str):
        self.code = code
        super().__init__(field, reason)


def validate_project_name(name: str) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise ProjectInitError("project", "项目名仅支持小写字母、数字和下划线", "invalid_project")


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


@dataclass(frozen=True)
class Workspace:
    workspace: Path
    projects: Path
    reports: Path
    runs: Path
    local: Path

    @classmethod
    def from_config(cls, config: Config) -> "Workspace":
        def resolve(name: str, default: Path | None = None) -> Path:
            value = config.paths[name]
            try:
                return (config.engine_root / value).resolve() if value is not None else default.resolve()
            except (OSError, RuntimeError, ValueError) as exc:
                raise ConfigError(PATH_OPTIONS[name], "无法解析配置路径") from exc

        root = resolve("workspace")
        return cls(root, resolve("projects", root / "projects"),
                   resolve("reports", root / "reports"), resolve("runs", root / "runs"),
                   resolve("local", root / ".local"))

    def paths(self) -> dict[str, str]:
        return {name: str(getattr(self, name)) for name in PATH_OPTIONS}

    def _validate_locations(self):
        seen = {}
        for name in PATH_OPTIONS:
            path = getattr(self, name)
            key = PATH_OPTIONS[name]
            if name != "workspace":
                if path in seen:
                    raise ConfigError(key, f"与 {seen[path]} 指向同一目录：{path}")
                seen[path] = key
            try:
                if path.exists() and not path.is_dir():
                    raise ConfigError(key, f"路径不是目录：{path}")
            except OSError as exc:
                raise ConfigError(key, f"无法访问目录：{path}") from exc

    def check(self):
        self._validate_locations()
        for name in PATH_OPTIONS:
            path = getattr(self, name)
            key = PATH_OPTIONS[name]
            try:
                if not path.is_dir():
                    raise ConfigError(key, f"目录不存在：{path}，请执行 workspace init")
                with os.scandir(path):
                    pass
                if name != "workspace":
                    with tempfile.NamedTemporaryFile(prefix=".testpilot-check-", dir=path):
                        pass
            except OSError as exc:
                raise ConfigError(key, f"目录不可访问或不可写：{path}") from exc

    def init(self):
        self._validate_locations()
        for name in PATH_OPTIONS:
            path = getattr(self, name)
            try:
                path.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise ConfigError(PATH_OPTIONS[name], f"无法创建目录：{path}") from exc
        self.check()

    def project(self, name: str) -> Path:
        validate_project_name(name)
        path = self.projects / name
        if not path.is_dir():
            raise ConfigError("project", f"找不到项目目录：{path}，请先创建外部项目")
        return path

    def init_project(self, name: str, project_id: str) -> Path:
        validate_project_name(name)
        try:
            if str(UUID(project_id)) != project_id:
                raise ValueError
        except (ValueError, TypeError, AttributeError) as exc:
            raise ProjectInitError("project_id", "项目 ID 必须为规范的 UUID", "invalid_project") from exc
        self.check()
        path = self.projects / name
        marker = path / ".testpilot-project.json"
        identity = {"project_id": project_id, "project": name}
        conflict = ProjectInitError("project", "同名目录已存在或无法确认项目归属", "project_conflict")
        try:
            if is_link(path) or not path.resolve().is_relative_to(self.projects):
                raise conflict
            try:
                path.mkdir()
            except FileExistsError:
                if not path.is_dir() or is_link(path) or is_link(marker) or not marker.is_file():
                    raise conflict
                try:
                    actual = json.loads(marker.read_text(encoding="utf-8"))
                except (ValueError, OSError) as exc:
                    raise conflict from exc
                if actual != identity:
                    raise conflict
            else:
                try:
                    with marker.open("x", encoding="utf-8") as handle:
                        json.dump(identity, handle, ensure_ascii=False)
                        handle.flush()
                        os.fsync(handle.fileno())
                except OSError:
                    # Remove the newly acquired empty directory only if it is still empty.
                    # A partial marker is left for explicit recovery, never overwritten.
                    try:
                        path.rmdir()
                    except OSError:
                        pass
                    raise
            for folder in ("requirements", "cases", "tests", "pages"):
                child = path / folder
                if is_link(child) or (child.exists() and not child.is_dir()):
                    raise ProjectInitError("project", f"项目子目录冲突：{folder}", "project_conflict")
                child.mkdir(exist_ok=True)
        except OSError as exc:
            raise ProjectInitError("project", f"无法初始化项目目录：{name}", "project_init_failed") from exc
        return path

    def create_run_dir(self, project: str, mode: str) -> Path:
        parent = self.runs / project / mode
        try:
            parent.mkdir(parents=True, exist_ok=True)
            return Path(tempfile.mkdtemp(prefix="run-", dir=parent))
        except OSError as exc:
            raise ConfigError("TP_RUNS_DIR", f"无法创建运行目录：{parent}") from exc
