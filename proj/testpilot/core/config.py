"""Load the engine's own settings, independently of the caller's directory."""

from dataclasses import dataclass, field
import os
from pathlib import Path
from collections.abc import Mapping
from io import StringIO
from uuid import UUID

from dotenv.parser import parse_stream


ENGINE_ROOT = Path(__file__).resolve().parents[2]
PATH_OPTIONS = {
    "workspace": "TP_WORKSPACE",
    "projects": "TP_PROJECTS_DIR",
    "reports": "TP_REPORTS_DIR",
    "runs": "TP_RUNS_DIR",
    "local": "TP_LOCAL_DIR",
}


class ConfigError(ValueError):
    def __init__(self, field: str, reason: str):
        self.field = field
        self.reason = reason
        super().__init__(f"{field}: {reason}")


def read_env(path: Path) -> dict[str, str]:
    """Read UTF-8 KEY=value lines, including quoted paths and inline comments."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError) as exc:
        raise ConfigError(".env", "无法读取 UTF-8 配置文件") from exc

    values = {}
    for binding in parse_stream(StringIO(text)):
        if binding.error:
            raise ConfigError(f".env 第 {binding.original.line} 行", "配置格式无效")
        if binding.key is None:
            continue
        if "=" in binding.key or "\0" in binding.key:
            raise ConfigError(f".env 第 {binding.original.line} 行", "配置键无效")
        if binding.value is None or "\0" in binding.value:
            raise ConfigError(binding.key, "需要有效的 KEY=value 配置")
        values[binding.key] = binding.value
    return values


def configuration_uuid(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConfigError("TP_CONFIGURATION_ID", "配置 ID 必须为有效 UUID") from exc


@dataclass(frozen=True)
class Config:
    engine_root: Path
    paths: Mapping[str, str | None]
    url: str
    channel: str
    auth: bool
    environment: Mapping[str, str] = field(repr=False)
    configuration_id: str | None = None


def load_config(
    options: Mapping[str, str | bool | None],
    *,
    engine_root: Path = ENGINE_ROOT,
    environ: Mapping[str, str] | None = None,
) -> Config:
    engine_root = engine_root.resolve()
    environment = read_env(engine_root / ".env")
    environment.update(os.environ if environ is None else environ)

    def get(option: str, key: str, default=None):
        value = options.get(option)
        return environment.get(key, default) if value is None else value

    paths = {
        name: get(name, key, "../workspace" if name == "workspace" else None)
        for name, key in PATH_OPTIONS.items()
    }
    for name, value in paths.items():
        if value is not None and (not value.strip() or "\0" in value):
            raise ConfigError(PATH_OPTIONS[name], "路径不能为空或包含无效字符")
    channel = get("channel", "TP_CHANNEL", "msedge" if os.name == "nt" else "chromium")
    if not channel.strip():
        raise ConfigError("TP_CHANNEL", "浏览器通道不能为空")
    auth = get("auth", "TP_AUTH", "0")
    if auth not in (True, False, "0", "1"):
        raise ConfigError("TP_AUTH", "应为 0 或 1")
    configuration_id = get("configuration_id", "TP_CONFIGURATION_ID")
    if configuration_id is not None:
        configuration_id = configuration_uuid(configuration_id)
    return Config(engine_root, paths, get("url", "TP_URL", ""), channel,
                  auth in (True, "1"), environment, configuration_id)
