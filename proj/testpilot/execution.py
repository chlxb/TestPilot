"""Machine-readable output for a single explicitly identified exploration."""
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET


def wait_start(identifier: str) -> bool:
    if sys.stdin.readline().strip() != f"START {identifier}":
        return False

    fd = os.dup(sys.stdin.fileno())

    def watch_parent():
        try:
            closed = os.read(fd, 1) == b""
        finally:
            os.close(fd)
        if closed:
            # The platform owns a separate process group (or Windows Job).
            if os.name != "nt" and os.getpgrp() == os.getpid():
                os.killpg(os.getpgrp(), signal.SIGTERM)
            else:
                os._exit(2)

    threading.Thread(target=watch_parent, daemon=True).start()
    return True


class Execution:
    def __init__(self, identifier, project, config, workspace, run, report):
        self.file = run / "execution.json"
        self.report = report
        self.stages = []
        self.data = {
            "version": 1, "execution_id": identifier, "project": project,
            "configuration_id": config.configuration_id, "mode": "explore",
            "phase": "running", "browser_channel": config.channel,
            "run_path": run.relative_to(workspace.runs).as_posix(),
            "report_path": report.relative_to(workspace.reports).as_posix(),
            "exit_code": None, "result": None, "pages": None, "issue_count": None, "error_code": None,
        }

    def write_report_identity(self):
        with (self.report / ".testpilot-execution.json").open("x", encoding="utf-8") as stream:
            json.dump({key: self.data[key] for key in ("version", "execution_id", "project", "configuration_id",
                                                       "mode", "report_path")}, stream)
            stream.flush()
            os.fsync(stream.fileno())

    def write(self):
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.file.parent,
                                         prefix=".execution-", delete=False) as stream:
            temp = Path(stream.name)
            try:
                json.dump(self.data, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            except BaseException:
                stream.close()
                temp.unlink(missing_ok=True)
                raise
        try:
            os.replace(temp, self.file)
        finally:
            temp.unlink(missing_ok=True)

    def pytest_runtest_logreport(self, report):
        self.stages.append((report.when, report.outcome, report.longreprtext if report.failed else ""))

    def result(self, code):
        try:
            data = json.loads((self.report / "explore.json").read_text(encoding="utf-8"))
            if data["collection_complete"] is not True or not isinstance(data["pages"], list) or not data["pages"]:
                return None
            if not (self.report / "report.html").stat().st_size:
                return None
            ET.parse(self.report / "results.xml")
            pages = len(data["pages"])
            issues = sum(len(page["issues"]) for page in data["pages"])
            if len(self.stages) != 3 or self.stages[0][:2] != ("setup", "passed") or self.stages[2][:2] != ("teardown", "passed"):
                return None
            call = self.stages[1]
            if code == 0 and issues == 0 and call[:2] == ("call", "passed"):
                return "no_findings", pages, issues
            if code == 1 and issues > 0 and call[:2] == ("call", "failed") and "发现待核实异常" in call[2]:
                return "findings", pages, issues
        except (OSError, ValueError, KeyError, TypeError, ET.ParseError):
            pass
        return None

    def finish(self, code):
        result = self.result(code)
        if result:
            classification, pages, issues = result
            self.data.update(phase="finished", exit_code=code, result=classification, pages=pages, issue_count=issues)
        else:
            self.data.update(phase="failed", exit_code=code, result="unavailable", error_code="exploration_incomplete")
        self.write()
