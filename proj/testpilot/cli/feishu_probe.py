"""Explicit preview and single-use commit for the Bug table."""
import argparse
import hashlib
import json
import sys
from uuid import UUID, uuid4

from testpilot.core.config import ConfigError, load_config
from testpilot.integrations.feishu.feishu import ProbeError, Rejected, authenticate, create_record, resolve_base
from testpilot.project_adapters.feishu_config import settings
from testpilot.core.workspace import Workspace, is_link

from .identity import owner


def probe(config, project, commit):
    trial = commit if commit is not None else str(uuid4())
    try:
        if str(UUID(trial)) != trial:
            raise ValueError
    except ValueError:
        raise ProbeError("请提供预览生成的规范试验 UUID") from None
    workspace = Workspace.from_config(config)
    workspace.check()
    project_id = owner(workspace, project)
    target = settings(config, project)
    field = target.probe_field
    if not field or not field.isprintable():
        raise ProbeError(f"请设置 TP_FEISHU_{project.upper()}_PROBE_FIELD 指定试验文本列")
    directory = workspace.local / "feishu-probes"
    directory.mkdir(mode=0o700, exist_ok=True)
    if is_link(directory):
        raise ProbeError("试验目录不允许链接")
    token = authenticate(target) if target.node else None
    base = resolve_base(target, token)
    text = f"【TestPilot 联调测试，请忽略】{project.upper()} 单条写入验证 {trial}"
    fields = {field: text}
    identity = [project, project_id, target.app_id, base, target.table, target.label, fields]
    digest = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    snapshot = directory / f"{trial}.json"
    if commit:
        if is_link(snapshot) or not snapshot.is_file():
            raise ProbeError("找不到对应预览")
        expected = {"project": project, "table": target.table, "digest": digest}
        try:
            if json.loads(snapshot.read_text(encoding="utf-8")) != expected:
                raise ProbeError("项目、应用、目标或内容与预览不匹配")
        except ValueError:
            raise ProbeError("预览文件无效") from None
        claim = directory / f"{trial}.claimed"
        if claim.exists():
            raise ProbeError(f"试验 {trial} 已占用或已执行，请核对原表")
        token = token or authenticate(target)
        try:
            claim.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            raise ProbeError(f"试验 {trial} 已占用或已执行，请核对原表") from None
        hint = f"请在原表按试验编号 {trial} 核对，注意视图筛选"
        try:
            record = create_record(token, base, target.table, fields)
        except Rejected as error:
            raise ProbeError(f"{error}，试验 {trial} 被拒绝。检查应用权限、表授权及 {field} 字段") from None
        except (ProbeError, KeyboardInterrupt, OSError) as error:
            reason = str(error) if isinstance(error, ProbeError) else "请求中断"
            raise ProbeError(f"{reason}，结果未确认，禁止重发。{hint}") from None
        print(f"新增成功 record_id={record}。{hint}")
        return
    with snapshot.open("x", encoding="utf-8") as handle:
        json.dump({"project": project, "table": target.table, "digest": digest}, handle)
    print(f"仅预览，未新增。项目 {project}，目标 {target.label} ({target.table})")
    print(f"{field}　{text}")
    print(f"核对默认值、自动化及授权后执行 python -m testpilot feishu probe {project} --commit {trial}")


def command(argv, root):
    parser = argparse.ArgumentParser(prog="python -m testpilot feishu", allow_abbrev=False)
    parser.add_argument("operation", choices=["probe"])
    parser.add_argument("project")
    parser.add_argument("--commit", metavar="UUID", help="提交已核对的预览，仅限一次")
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error("不支持该参数，凭据只能通过本地配置提供")
    try:
        probe(load_config({}, engine_root=root), args.project, args.commit)
    except (ProbeError, ConfigError) as error:
        print(error, file=sys.stderr)
        return 1
    except OSError:
        print("本地试验目录读写失败", file=sys.stderr)
        return 1
    return 0
