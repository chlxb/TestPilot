"""Read the v2 regression protocol independently of the engine interpreter."""
import json
import re
from pathlib import Path
from xml.etree import ElementTree

from app.repositories.regression import checksum, selection
from app.core.errors import ProjectError

STATES = ("passed", "failed", "skipped", "blocked", "not_run")


def selection_message(task):
    items = selection(task["cases"])
    if not items or checksum(items) != task["selection_digest"]:
        raise ProjectError(409, "selection_changed", "回归任务清单校验失败")
    return {"items": items, "project_id": task["project_id"], "configuration_id": task["configuration_id"],
            "execution_id": task["id"], "project": task["project_code"]}


def validate_results(task, data):
    if not isinstance(data, dict):
        raise ValueError
    for field, value in {"version":2,"execution_id":task["id"], "project_id":task["project_id"],
                         "configuration_id":task["configuration_id"], "mode":"regression",
                         "selection_digest":task["selection_digest"],"report_path":task["report_path"]}.items():
        if data.get(field) != value:
            raise ValueError
    rows = data["items"]
    if not isinstance(rows,list) or [r["case_id"] for r in rows] != [r["case_id"] for r in task["cases"]]:
        raise ValueError
    counts = dict.fromkeys(STATES, 0)
    for row in rows:
        if row["outcome"] not in counts or type(row["duration_ms"]) is not int or row["duration_ms"] < 0:
            raise ValueError
        counts[row["outcome"]] += 1
        if (not isinstance(row["observations"],list) or not isinstance(row["reason"],str)
                or set(row) - {"observations","reason","outcome","case_id","duration_ms","evidence"}):
            raise ValueError
        for obs in row["observations"]:
            if (set(obs) != {"label","actual","expected","matched"} or type(obs["matched"]) is not bool
                    or any(not isinstance(obs[k], str) or len(obs[k])>240 for k in ("label","expected","actual"))):
                raise ValueError
        if not isinstance(row.get("evidence",[]),list) or any(
                path != f'evidence/{row["case_id"]}.png' for path in row.get("evidence",[])):
            raise ValueError
    if not rows or counts != data["counts"] or any(type(x) is not int for x in data["counts"].values()):
        raise ValueError
    return counts


def classify(counts):
    if counts["not_run"]:
        return "unavailable"
    if counts["failed"]:
        return "failed"
    if not counts["passed"]:
        return "no_execution"
    if counts["skipped"] or counts["blocked"]:
        return "incomplete"
    return "passed"


def regression_manifest(task, data, report, projected, exit_code, safe_path):
    if (data["project_id"] != task["project_id"] or data["selection_digest"] != task["selection_digest"]
            or data["headed"] is not bool(task["headed"])):
        raise ValueError
    path = safe_path(report, "regression.json")
    if not path.is_file() or path.stat().st_size > 32_000_000:
        raise ValueError
    results = json.loads(path.read_bytes())
    counts = validate_results(dict(task) | {"report_path":data["report_path"]}, results)
    if digest_mismatch(data, results, counts):
        raise ValueError
    projected.update(counts=counts, results_digest=data["results_digest"])
    if projected["phase"] == "finished":
        expected = classify(counts)
        allowed = (1,) if counts["failed"] else (0,1) if counts["blocked"] else (0,)
        if (expected == "unavailable" or projected["result"] != expected
                or type(data["exit_code"]) is not int or data["exit_code"] not in allowed
                or (exit_code is not None and data["exit_code"] != exit_code)
                or not safe_path(report, "report.html").stat().st_size):
            raise ValueError
        ElementTree.parse(safe_path(report, "results.xml"))
    return projected


def digest_mismatch(data, results, counts):
    return data["results_digest"] != checksum(results) or data["counts"] != counts
