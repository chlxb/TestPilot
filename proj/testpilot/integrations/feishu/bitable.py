"""Business-independent Feishu Base operations."""
import re
from urllib.parse import urlencode

from testpilot.integrations.feishu.feishu import ProbeError, authenticate, resolve_base
from testpilot.integrations.feishu.feishu_http import request


class Table:
    def __init__(self, target):
        self.target = target
        self.token = authenticate(target)
        self.base = resolve_base(target, self.token)
        self.tables = f"bitable/v1/apps/{self.base}/tables"
        self.path = f"{self.tables}/{target.table}"

    def _pages(self, stage, path, payload=None):
        params = {"page_size": 100}
        seen = set()
        items = []
        while True:
            response = request(stage, path + "?" + urlencode(params), token=self.token, payload=payload)
            page = response.get("data")
            if not isinstance(page, dict) or not isinstance(page.get("items"), list):
                raise ProbeError(f"{stage} 分页响应不完整")
            if not all(isinstance(item, dict) for item in page["items"]):
                raise ProbeError(f"{stage} 条目无效")
            items.extend(page["items"])
            if page.get("has_more") is False:
                return items
            cursor = page.get("page_token")
            if page.get("has_more") is not True or not isinstance(cursor, str) or not cursor or cursor in seen:
                raise ProbeError(f"{stage} 分页游标重复或缺失")
            seen.add(cursor)
            params["page_token"] = cursor

    def list_tables(self):
        return [{"id": item["table_id"], "name": item["name"]}
                for item in self._pages("列出表", self.tables)]

    def schema(self):
        result = {}
        for item in self._pages("读取字段", self.path + "/fields"):
            key = item.get("field_id")
            if not key or key in result or not item.get("field_name") or type(item.get("type")) is not int:
                raise ProbeError("字段标识重复或元数据不完整")
            prop = item.get("property") or {}
            result[key] = dict(name=item["field_name"], type=item["type"],
                               ui=item.get("ui_type"), primary=item.get("is_primary"),
                               writable=item.get("is_writable"),
                               options=[{"id": o.get("id"), "name": o["name"]}
                                        for o in prop.get("options") or []])
        if not result:
            raise ProbeError("未获取字段")
        return result

    def create(self, fields):
        from testpilot.integrations.feishu.feishu import create_record
        return create_record(self.token, self.base, self.target.table, fields)

    def _record(self, record_id, fields=None):
        if not re.fullmatch(r"rec[A-Za-z0-9]+", record_id):
            raise ProbeError("记录 ID 无效")
        path = f"{self.path}/records/{record_id}"
        if fields is None:
            response = request("读取记录", path, token=self.token)
        else:
            if not fields:
                raise ProbeError("更新字段为空")
            response = request("更新记录", path, token=self.token, method="PUT", payload={"fields": fields})
        data = response.get("data")
        item = data.get("record") if isinstance(data, dict) else None
        if not isinstance(item, dict) or item.get("record_id") != record_id:
            raise ProbeError("记录回执缺失或 ID 不符")
        return item

    def read(self, record_id):
        return self._record(record_id)["fields"]

    def update(self, record_id, fields):
        return self._record(record_id, fields)["record_id"]

    def search(self, name, value):
        if not name or not value:
            raise ProbeError("需要查询条件")
        condition = {"field_name": name, "operator": "contains", "value": [value]}
        return self._pages("记录查询", self.path + "/records/search", {
            "field_names": [name], "filter": {"conjunction": "and", "conditions": [condition]}})


    def upload(self, name, content):
        from uuid import uuid4
        if not name or re.search(r'["\\/\x00-\x1f]', name) or not 0 < len(content) <= 20 * 1024**2:
            raise ProbeError("文件名或大小无效")
        boundary = uuid4().hex
        parts = bytearray()
        for key, value in (("file_name", name), ("parent_type", "bitable_image"),
                           ("parent_node", self.base), ("size", len(content))):
            parts.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
        parts.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                     'Content-Type: application/octet-stream\r\n\r\n'.encode())
        parts.extend(content)
        parts.extend(f"\r\n--{boundary}--\r\n".encode())
        response = request("上传截图", "drive/v1/medias/upload_all", token=self.token,
                           payload=bytes(parts), content_type=f"multipart/form-data; boundary={boundary}")
        data = response.get("data")
        ref = data.get("file_token") if isinstance(data, dict) else None
        if not isinstance(ref, str) or not ref:
            raise ProbeError("上传缺少文件回执")
        return ref

    def upload_files(self, files, saved, persist):
        """Save each acknowledgement before starting the next file."""
        for name, content in files.items():
            if name not in saved:
                saved[name] = self.upload(name, content)
                persist()
        return [{"file_token": saved[name]} for name in files]

