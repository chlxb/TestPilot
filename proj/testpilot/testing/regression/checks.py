"""Identify trusted, project-local pytest nodes without collecting them during catalog reads."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

import pytest
from uuid import UUID, uuid4

from testpilot.core.workspace import is_link


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def write_json(path, value):
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(canonical(value))
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def check_file(project, node):
    if not isinstance(node, str) or len(node) > 720:
        raise ValueError("检查标识无效")
    relative, sep, target = node.partition("::")
    parts = relative.split("/")
    if (not sep or parts[0] != "tests" or len(parts) < 2
            or not all(re.fullmatch(r"[\w-]+", p) for p in parts[1:-1])
            or not re.fullmatch(r"test_[\w-]+\.py", parts[-1])
            or not re.fullmatch(r"(?:Test\w*::)?test_\w+(?:\[[\w.-]+\])?", target)):
        raise ValueError("仅支持 tests 下精确的单条检查标识")
    file = project
    for part in parts:
        file = file / part
        if is_link(file):
            raise ValueError("检查路径不能包含链接")
    if not file.is_file() or not file.resolve().is_relative_to(project.resolve()):
        raise ValueError("检查不存在或已越界")
    return file


def check_spec(project, pid, case_id, revision, node):
    if (str(UUID(case_id)) != case_id or type(revision) is not int or revision < 1
            or str(UUID(pid)) != pid):
        raise ValueError("用例或修订无效")
    script = check_file(project, node)
    return {"project_id": pid, "case_id": case_id, "revision": revision, "node": node,
            "script": node.partition("::")[0], "sha256": hashlib.sha256(script.read_bytes()).hexdigest()}


def verification_folder(project):
    folder = project / "cases" / "verified"
    if any(is_link(p) for p in (project, folder.parent, folder)):
        raise ValueError("验证目录无效")
    return folder


def verification_key(workspace, create=False):
    # Keep verification credentials outside script and report directories.
    key = workspace.local / ".verification-key"
    if is_link(key):
        raise ValueError("验证标记无效")
    if create and not key.exists():
        workspace.local.mkdir(exist_ok=True, parents=True)
        try:
            with os.fdopen(os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
                stream.write(secrets.token_bytes(32))
        except FileExistsError:
            pass
    if not key.is_file() or key.stat().st_size != 32:
        raise ValueError("验证标记不可用")
    return key.read_bytes()


def record_check(workspace, project, spec, report, outcome):
    if outcome not in ("passed", "failed"):
        raise ValueError("检查未实际执行")
    if check_spec(project, spec["project_id"], spec["case_id"], spec["revision"], spec["node"]) != spec:
        raise ValueError("验证期间检查已变更")
    folder = verification_folder(project)
    folder.mkdir(parents=True, exist_ok=True)
    record = spec | {"verification_id": str(uuid4()), "outcome": outcome,
                     "report": report.relative_to(workspace.reports).as_posix()}
    signature = hmac.digest(verification_key(workspace, True), canonical(record), "sha256").hex()
    write_json(folder / (spec["case_id"] + ".json"), {"record": record, "signature": signature})
    return record


def catalog(workspace, project, pid):
    folder = verification_folder(project)
    items, invalid = [], []
    if not folder.exists():
        return {"items": items, "invalid": invalid}
    for file in sorted(folder.glob("*.json")):
        try:
            if is_link(file) or not file.is_file() or file.stat().st_size > 8192:
                raise ValueError
            record_file = json.loads(file.read_bytes())
            record = record_file["record"]
            signature = hmac.digest(verification_key(workspace), canonical(record), "sha256").hex()
            if not hmac.compare_digest(signature, record_file["signature"]) or file.stem != record["case_id"]:
                raise ValueError
            current = check_spec(project, pid, file.stem, record["revision"], record["node"])
            if any(record[k] != value for k, value in current.items()):
                raise ValueError
            items.append(record)
        except (OSError, TypeError, ValueError, KeyError, AttributeError):
            invalid.append(file.stem if re.fullmatch("[0-9a-f-]{36}", file.stem) else "invalid")
    return {"items": items, "invalid": invalid}


class ExactChecks:
    """Validate collection before handing control to the first fixture."""

    def __init__(self, specs):
        self.specs = specs
        self.lookup = {x["node"]: x for x in specs}
        self.collected = False
        self.results = {}
        self.phases = {}
        self.on_result = None

    def pytest_collection_finish(self, session):
        nodes = [item.nodeid for item in session.items]
        if (not self.specs or session.testsfailed or len(nodes) != len(self.specs)
                or len(self.lookup) != len(nodes) or set(nodes) != self.lookup.keys()):
            pytest.exit("选中清单与实际收集不符，取消整批执行", returncode=4)
        by_id = {item.nodeid: item for item in session.items}
        session.items[:] = [by_id[node] for node in self.lookup]
        self.collected = True

    def pytest_runtest_logreport(self, report):
        if report.nodeid not in self.lookup:
            return
        node = report.nodeid
        phases = self.phases.setdefault(node, {})
        phases[report.when] = report
        if report.when != "teardown":
            return
        call = phases.get("call")
        if any(p.failed for stage,p in phases.items() if stage != "call"):
            outcome = "blocked"
        elif any(p.skipped for p in phases.values()):
            outcome = "skipped"
        elif call is None:
            outcome = "blocked"
        elif call.failed:
            outcome = "failed" if getattr(call, "assertion_failure", False) else "blocked"
        else:
            outcome = "passed"
        self.results[node] = {"case_id": self.lookup[node]["case_id"], "outcome": outcome,
                              "duration_ms": round(sum(p.duration for p in phases.values()) * 1000)}

        row = self.results[node]
        row["observations"] = getattr(call, "observations", [])
        row["reason"] = {"blocked": "准备、运行环境或清理阶段异常", "failed": "实际结果与断言不符",
                         "skipped": "检查已跳过", "passed": ""}[outcome]
        row["evidence"] = getattr(call, "proof", [])
        if self.on_result:
            self.on_result()

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_makereport(self, item, call):
        report = yield
        report.assertion_failure = bool(call.excinfo and isinstance(call.excinfo.value, AssertionError))
        if call.when == "call":
            report.observations = getattr(item, "tp_observations", [])
            report.proof = []
            if report.failed and item.nodeid in self.lookup and "page" in item.funcargs:
                folder = Path(os.environ["TP_REPORT"]) / "evidence"
                target = folder / (self.lookup[item.nodeid]["case_id"] + ".png")
                try:
                    folder.mkdir(exist_ok=True)
                    item.funcargs["page"].screenshot(path=target, timeout=3000)
                    report.proof.append("evidence/" + target.name)
                except Exception:
                    # A closed page must not mask the original assertion.
                    pass
        return report
