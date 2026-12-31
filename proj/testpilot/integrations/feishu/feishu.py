"""Feishu resource operations and compatibility exports."""
import re

from testpilot.integrations.feishu.feishu_http import ProbeError, Rejected, authenticate, request
from .target import Settings, base_token


def resolve_base(target, token):
    if target.base:
        return target.base
    try:
        result = request("Wiki 节点", "wiki/v2/spaces/get_node?token=" + target.node, token=token)
        node = result["data"]["node"]
        if node["obj_type"] != "bitable" or node["obj_token"] == target.node:
            raise ProbeError("节点未指向有效多维表格")
        return base_token(node["obj_token"])
    except (KeyError, TypeError, ProbeError) as error:
        detail = str(error) if isinstance(error, ProbeError) else "节点响应不完整"
        raise ProbeError(f"Wiki 解析失败，{detail}。检查节点访问权限或配置已核实的 Base 标识") from None


def create_record(token, base, table, fields):
    path = f"bitable/v1/apps/{base}/tables/{table}/records"
    data = request("新增记录", path, token=token, payload={"fields": fields})
    try:
        record = data["data"]["record"]["record_id"]
    except (KeyError, TypeError):
        record = None
    if not isinstance(record, str) or not re.fullmatch(r"rec[a-zA-Z0-9]+", record):
        raise ProbeError("响应缺少有效记录 ID")
    return record
