"""Local, report-backed findings. Report text is data only."""
import json
from pathlib import Path
from xml.etree import ElementTree

from testpilot.core.errors import OperationError
from testpilot.core.assets import confined


def source(ws, project, report):
    path = Path(report)
    if len(path.parts) != 2 or path.parts[0] not in {"explore", "acceptance", "regression"}:
        raise OperationError("报告应为模式/报告目录")
    folder = confined(ws.reports, Path(project) / path)
    if not folder.is_dir():
        raise OperationError("报告目录不存在")
    return folder


def finding(folder, name, case):
    path = confined(folder, name)
    if name == "results.xml":
        nodes = [n for n in ElementTree.parse(path).iter("testcase") if n.get("name") == case]
        if len(nodes) != 1:
            raise OperationError("用例缺失或名称不唯一")
        node = nodes[0]
        if node.find("error") is not None or node.find("skipped") is not None:
            return "blocked"
        return "failed" if node.find("failure") is not None else "passed"
    if name not in ("goal.json", "explore.json", "regression.json"):
        raise OperationError("不支持的报告来源")
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = obj if isinstance(obj, list) else obj.get("scenarios", obj.get("items", []))
    matches = [r for r in rows if str(r.get("id") or r.get("case_id") or r.get("steps")) == case]
    if len(matches) != 1:
        raise OperationError("无法唯一定位场景")
    return matches[0].get("outcome", "unknown")


def assess(folder, data):
    outcome = finding(folder, data["source"], data["case"])
    missing = [k for k in ("title", "basis", "expected", "actual")
               if not isinstance(data.get(k), str) or not data[k].strip()]
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps or not all(isinstance(x, str) and x.strip() for x in steps):
        missing.append("steps")
    if outcome not in ("failed", "mismatch") or data.get("category") != "business":
        missing.append("可核实的业务偏差")
    evidence = data.get("evidence")
    if not isinstance(evidence, list) or not evidence or not all(confined(folder, x).is_file() for x in evidence):
        missing.append("本次报告证据")
    return missing


def draft(ws, project, data):
    folder = source(ws, project, data["report"])
    missing = assess(folder, data)
    return {"status": "待核实" if missing else "待审核", "missing": missing, "draft": data}
