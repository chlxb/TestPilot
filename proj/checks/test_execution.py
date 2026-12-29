from pathlib import Path
from uuid import uuid4
import json
import os
import subprocess
import sys

import pytest

from testpilot.config import load_config
from testpilot.workspace import Workspace
from testpilot.execution import Execution

ENGINE = Path(__file__).resolve().parents[1]


def test_execution_manifest(tmp_path):
    config = load_config({"workspace": str(tmp_path / "中文 空间")}, environ={})
    ws = Workspace.from_config(config)
    ws.init()
    identifier = str(uuid4())
    run = ws.create_run_dir("sample", "explore", identifier)
    with pytest.raises(ValueError):
        ws.create_run_dir("sample", "explore", identifier)
    other = ws.create_run_dir("sample", "explore", str(uuid4()))
    assert other != run
    report = ws.reports / "sample/explore/20261223-100000_entry"
    report.mkdir(parents=True)
    execution = Execution(identifier, "sample", config, ws, run, report)
    execution.write()
    assert json.loads(execution.file.read_text())["phase"] == "running"
    execution.stages = [("setup", "passed", ""), ("call", "failed", "发现待核实异常"), ("teardown", "passed", "")]
    (report / "explore.json").write_text(json.dumps({"collection_complete": True, "pages": [{"issues": ["error"]}]}))
    (report / "report.html").write_text("<html/>")
    (report / "results.xml").write_text("<testsuites/>")
    execution.finish(1)
    assert json.loads(execution.file.read_text())["result"] == "findings"
    (report / "results.xml").unlink()
    execution.finish(1)
    assert json.loads(execution.file.read_text())["result"] == "unavailable"


def test_managed_exploration(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("TP_")}
    env["PYTHONPATH"] = str(ENGINE)
    opts = ["--workspace", str(tmp_path / "工作 空间")]
    channel = os.getenv("TP_VERIFY_CHANNEL", "msedge" if os.name == "nt" else "chromium")
    def run(*args, expected=0, input=None):
        result = subprocess.run([sys.executable, "-m", "testpilot", *args, *opts], cwd=ENGINE,
                                env=env, capture_output=True, text=True, input=input, timeout=90)
        assert result.returncode == expected, result.stdout + result.stderr
        return result
    run("workspace", "init")
    root = tmp_path / "工作 空间"
    pid = str(uuid4())
    run("project", "init", "demo", "--project-id", pid)
    site = root / "projects/demo/site"
    site.mkdir()
    (site / "index.html").write_text('<html><head><link rel="icon" href="data:,"></head><body>hello</body></html>')
    def args(identifier, *extra):
        return ("explore", "demo", "--project-id", pid, "--execution-id", identifier,
                "--channel", channel, "--url", "", "--no-auth", *extra)
    rejected = str(uuid4())
    run(*args(rejected, "--wait-start"), expected=2, input="")
    assert not (root / "runs/demo/explore").exists()
    run("explore", "demo", "--execution-id", "bad", "--url", "", expected=2)
    run(*args(str(uuid4()), "--project-id", str(uuid4())), expected=2)
    for findings in (False, True):
        if findings:
            (site / "index.html").write_text('<html><head><link rel="icon" href="data:,"></head><body>hello<script>console.error("test finding")</script></body></html>')
        identifier = str(uuid4())
        run(*args(identifier), expected=int(findings))
        manifest = json.loads((root / f"runs/demo/explore/run-{identifier}/execution.json").read_text())
        assert manifest["result"] == ("findings" if findings else "no_findings")
        assert (root / "reports" / manifest["report_path"] / "report.html").is_file()
        bundle = json.loads((root / f"projects/demo/cases/explore/{identifier}.json").read_text(encoding="utf-8"))
        assert bundle["task_id"] == identifier and bundle["project_id"] == pid
        assert bundle["cases"][0]["kind"] == ("finding" if findings else "navigation")
        run(*args(identifier), expected=2)
    missing = str(uuid4())
    run(*args(missing, "--auth", "--configuration-id", str(uuid4())), expected=2)
    assert not (root / f"runs/demo/explore/run-{missing}").exists()
