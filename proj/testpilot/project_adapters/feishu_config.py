"""Resolve local application credentials and table settings per project."""
from testpilot.integrations.feishu.target import Settings, base_token
import os
import re
from urllib.parse import parse_qs, urlsplit

from testpilot.core.config import Config, ConfigError, read_env
from testpilot.core.errors import OperationError as ProbeError
from testpilot.core.workspace import validate_project_name
from . import ADAPTERS


def settings(config: Config, project: str, alias=None) -> Settings:
    validate_project_name(project)
    try:
        env = read_env(config.engine_root / ".env.feishu")
    except ConfigError:
        raise ProbeError("无法读取 proj/.env.feishu，请检查 UTF-8 编码及 KEY=value 格式") from None
    env.update(os.environ)
    prefix = f"TP_FEISHU_{project.upper()}_"
    adapter = ADAPTERS.get(project)
    credentials = prefix
    if adapter and not any(prefix + key in env for key in ("APP_ID", "APP_SECRET")):
        credentials = adapter.LEGACY_CREDENTIAL_PREFIX
    if alias and alias != "default":
        if not re.fullmatch("[a-z][a-z0-9_]*", alias):
            raise ProbeError("表别名无效")
        prefix = f"TP_FEISHU_TARGET_{len(project)}_{project.upper()}_{alias.upper()}_"

    def get(key):
        return env.get(prefix + key, "").strip()

    app_id = env.get(credentials + "APP_ID", "").strip()
    secret = env.get(credentials + "APP_SECRET", "").strip()
    if not re.fullmatch(r"cli_[a-zA-Z0-9]+", app_id) or not secret:
        raise ProbeError(f"请在 proj/.env.feishu 配对设置 {credentials}APP_ID 和 {credentials}APP_SECRET")
    probe_field = get("PROBE_FIELD") or (adapter.PROBE_FIELD if adapter else "")
    label, table = get("TABLE_NAME"), get("TABLE_ID")
    if not label.isprintable() or not label or not re.fullmatch(r"tbl[a-zA-Z0-9]+", table):
        raise ProbeError(f"配置错误，请检查 {prefix}TABLE_NAME 和 {prefix}TABLE_ID")
    if base := get("APP_TOKEN"):
        if f"/wiki/{base}" in get("WIKI_URL").split("?")[0]:
            raise ProbeError("不能把 Wiki 节点当作 Base 标识")
        return Settings(app_id, secret, label, table, base_token(base), "", probe_field)
    try:
        url = urlsplit(get("WIKI_URL"))
        if (url.scheme == "https" and re.fullmatch(r"[\w-]+\.feishu\.cn", url.netloc)
                and re.fullmatch(r"/wiki/[a-zA-Z0-9]+", url.path)
                and parse_qs(url.query, keep_blank_values=True).get("table") == [table]):
            return Settings(app_id, secret, label, table, "", url.path.split("/")[-1], probe_field)
    except ValueError:
        pass
    raise ProbeError(f"请配置 {prefix}APP_TOKEN 或含匹配 table 的飞书 Wiki 链接 {prefix}WIKI_URL")
