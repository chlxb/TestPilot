"""Controlled regression protocol. The parent owns the exact ordered list."""
import json
from xml.etree import ElementTree

from .checks import ExactChecks, catalog, digest, write_json
from testpilot.testing.execution import Execution


def read_selection(stream, args, config):
    line = stream.readline(1_048_577)
    if len(line) > 1_048_576 or not line.endswith(b"\n"):
        raise ValueError("缺少或超长的回归清单")
    data = json.loads(line)
    expected = {"project_id": args.project_id, "project": args.project,
                "execution_id": args.execution_id, "configuration_id": config.configuration_id}
    if not isinstance(data, dict) or data != (expected | {"items": data.get("items")}):
        raise ValueError("清单归属冲突")
    items = data["items"]
    if not isinstance(items, list) or not 1 <= len(items) <= 500:
        raise ValueError("回归清单须包含 1 至 500 条检查")
    seen = set()
    for item in items:
        if not isinstance(item, dict) or set(item) != {"case_id", "verification_id", "sha256", "revision", "node"}:
            raise ValueError("回归检查字段不完整")
        if (any(not isinstance(item[k], str) for k in ("case_id", "verification_id", "sha256", "node"))
                or type(item["revision"]) is not int or item["case_id"] in seen):
            raise ValueError("清单包含无效或重复用例")
        seen.add(item["case_id"])
    return items


def resolve_selection(workspace, project, pid, items):
    verified = {x["case_id"]: x for x in catalog(workspace, project, pid)["items"]}
    selected = []
    for item in items:
        record = verified.get(item["case_id"])
        if record is None or any(record.get(k) != value for k, value in item.items()):
            raise ValueError("已选检查关联失效，请重新验证")
        selected.append(record)
    if len({s["node"] for s in selected}) != len(selected):
        raise ValueError("多个用例指向同一检查")
    return selected


class ManagedRegression(Execution):
    def __init__(self, args, config, workspace, run, report, selection, specs):
        super().__init__(args.execution_id, args.project, config, workspace, run, report)
        self.data.update(version=2, mode="regression", project_id=args.project_id,
                         selection_digest=digest(selection), headed=args.headed)
        self.checks = ExactChecks(specs)
        self.checks.on_result = self.publish
        write_json(run / "selection.json", selection)
        self.publish()

    def publish(self):
        rows = [self.checks.results.get(spec["node"], {"case_id": spec["case_id"], "outcome": "not_run",
                                                        "duration_ms": 0, "observations": [], "reason": "暂无已核实终态"})
                for spec in self.checks.specs]
        counts = {key: sum(x["outcome"] == key for x in rows)
                  for key in ("passed", "failed", "skipped", "blocked", "not_run")}
        result = {k: self.data[k] for k in ("version", "execution_id", "project_id", "configuration_id",
                                           "selection_digest", "mode", "report_path")}
        result.update(items=rows, counts=counts)
        write_json(self.report / "regression.json", result)
        self.data.update(counts=counts, results_digest=digest(result))
        self.write()

    def finish(self, code):
        self.publish()
        counts = self.data["counts"]
        status = "unavailable"
        try:
            ElementTree.parse(self.report / "results.xml")
            if (self.checks.collected and not counts["not_run"] and code in (0, 1)
                    and (self.report / "report.html").stat().st_size):
                status = classify(counts)
        except (OSError, ElementTree.ParseError):
            pass
        if status == "unavailable":
            self.data.update(phase="failed", error_code="regression_incomplete")
        else:
            self.data.update(phase="finished")
        self.data.update(exit_code=code, result=status)
        self.write()


def classify(counts):
    if counts["failed"]:
        return "failed"
    if not counts["passed"]:
        return "no_execution"
    if counts["skipped"] or counts["blocked"]:
        return "incomplete"
    return "passed"
