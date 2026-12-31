"""Feishu mappings and record operations for the defect workflow."""
from testpilot.core.errors import OperationError as ProbeError
from testpilot.core.assets import digest
from .table_mapping import convert, identity, reviewed, reverse


def equivalent(expected, actual):
    if isinstance(expected, str) and isinstance(actual, list):
        return expected == "".join(item["text"] for item in actual)
    if isinstance(expected, list) and isinstance(actual, list):
        def normalize(items):
            return sorted(v["file_token"] if isinstance(v, dict) else v for v in items)
        return normalize(expected) == normalize(actual)
    return expected == actual



class FeishuTarget:
    namespace = "feishu-bugs"
    reverse = staticmethod(reverse)
    equivalent = staticmethod(equivalent)

    def __init__(self, table):
        self.table = table

    @property
    def application(self):
        return digest(self.table.target.app_id)

    @property
    def table_name(self):
        return self.table.target.table

    def identity(self, project_id):
        return identity(project_id, self.table)

    def bindings(self, local, alias, mapping, target):
        return reviewed(local, alias, mapping, target, self.table.schema())

    def prepare(self, mapping, bound, data, files):
        attachments = [dict(file_token=name) for name in files]
        columns = [bound[r["id"]]["name"] for r in mapping["fields"] if r["type"] == 17]
        if files and len(columns) != 1:
            raise ProbeError("请配置唯一截图字段")
        fields = convert(mapping, bound, {**data, "attachments": attachments})
        return fields, columns[0] if columns else None

    def title_rule(self, mapping):
        return next((r for r in mapping["fields"] if r.get("source") == "title"
                     or "{title}" in r.get("template", "")), None)

    def status_rule(self, mapping):
        return next((r for r in mapping["fields"] if r.get("source") == "status" and r["type"] == 3), None)

    def upload_files(self, files, uploads, persist):
        return self.table.upload_files(files, uploads, persist)

    def create(self, fields):
        return self.table.create(fields)

    def read(self, record):
        return self.table.read(record)

    def search(self, column, value):
        return self.table.search(column, value)

    def update(self, record, fields):
        return self.table.update(record, fields)
