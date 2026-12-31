"""Project-scoped declarative field mappings. No network access."""
import json
import re
from string import Formatter

from testpilot.integrations.feishu.feishu import ProbeError
from testpilot.core.assets import confined, digest


def select(project, alias, project_id):
    folder = confined(project, "integrations/feishu")
    names = sorted(p.stem for p in folder.glob("*.json") if re.fullmatch("[a-z][a-z0-9_]*", p.stem))
    if alias is None and len(names) == 1:
        alias = names[0]
    if alias not in names:
        raise ProbeError("请指定 --alias，候选 " + ", ".join(names))
    data = json.loads(confined(folder, alias + ".json").read_text(encoding="utf-8-sig"))
    if data["project_id"] != project_id or data["purpose"] != "bug" or data["version"] != 1:
        raise ProbeError("映射项目、用途或版本不符")
    return alias, data


def identity(project_id, table):
    return dict(project_id=project_id, table=table.target.table, base_digest=digest(table.base.encode()))


def check(mapping, target, schema):
    if any(mapping.get(key) != val for key, val in target.items()):
        raise ProbeError("项目或目标表与映射不符")
    bound = {}
    for rule in mapping["fields"]:
        key = rule["id"]
        if key not in schema or key in bound:
            raise ProbeError("字段不存在或重复绑定 " + str(key))
        field = schema[key]
        if field["type"] != rule["type"] or field.get("writable") is False:
            raise ProbeError("类型变化或字段只读 " + key)
        validate_rule(rule, field)
        bound[key] = field
    if not bound:
        raise ProbeError("映射为空")
    return bound


def approval(local, alias, mapping, bound, confirm=None, require=False):
    signature = digest([alias, mapping, bound])
    folder = confined(local, "feishu-approvals/" + digest([mapping["project_id"], alias])[:32])
    receipt = confined(folder, "approved")
    if confirm is not None:
        if confirm != signature:
            raise ProbeError("映射或结构变化，请重新审核")
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        receipt.write_text(signature, encoding="ascii")
    enabled = receipt.is_file() and receipt.read_text(encoding="ascii") == signature
    if require and not enabled:
        raise ProbeError("映射未确认或字段已变化，请重新审核")
    return {"signature": signature, "enabled": enabled}



def validate_rule(rule, field):
    kind = field["type"]
    source = rule.get("source")
    template = rule.get("template")
    if kind not in (1, 3, 4, 17) or bool(source) == bool(template):
        raise ProbeError("字段类型或来源不支持 " + rule["id"])
    if kind == 17 and source != "attachments":
        raise ProbeError("附件字段必须绑定 attachments")
    if template:
        if kind != 1 or any(key is not None and (not key.isidentifier() or fmt or conv)
                            for _, key, fmt, conv in Formatter().parse(template)):
            raise ProbeError("只允许文本占位符")
    elif not source.isidentifier():
        raise ProbeError("来源名称无效")
    if kind in (3, 4):
        names = [o["name"] for o in field["options"]]
        values = list(rule["options"].values())
        if not values or len(set(values)) != len(values) or any(not v or names.count(v) != 1 for v in values):
            raise ProbeError("选项不存在或存在歧义 " + rule["id"])


def text(value):
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return "\n".join(f"{i}. {v}" for i, v in enumerate(value, 1))
    if not isinstance(value, str) or not value.strip():
        raise ProbeError("缺少必要文本")
    return value


def convert(mapping, bound, data):
    fields = {}
    for rule in mapping["fields"]:
        key = rule["id"]
        field = bound[key]
        kind = field["type"]
        value = data.get(rule.get("source"))
        if "template" in rule:
            fmt = rule["template"]
            params = {k: text(data.get(k)) for _, k, _, _ in Formatter().parse(fmt) if k}
            value = fmt.format_map(params)
        if value in (None, "", []):
            if rule.get("optional"):
                continue
            raise ProbeError("缺少必填字段 " + key)
        if kind == 1:
            value = text(value)
        elif kind in (3, 4):
            values = [value] if kind == 3 else value
            if not isinstance(values, list) or any(v not in rule["options"] for v in values):
                raise ProbeError("未映射选项 " + key)
            converted = [rule["options"][v] for v in values]
            value = converted[0] if kind == 3 else converted
        elif kind == 17 and (not isinstance(value, list) or
                             not all(isinstance(v, dict) and v.get("file_token") for v in value)):
            raise ProbeError("附件引用无效")
        fields[field["name"]] = value
    if not fields:
        raise ProbeError("没有可提交内容")
    return fields


def reverse(rule, label):
    return next((key for key, value in rule["options"].items() if value == label), None)



def reviewed(local, alias, mapping, target, schema):
    bound = check(mapping, target, schema)
    approval(local, alias, mapping, bound, require=True)
    return bound

