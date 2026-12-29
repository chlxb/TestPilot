import json
from uuid import uuid4

import pytest

from testpilot.__main__ import main
from testpilot.config import load_config
from testpilot.workspace import Workspace
from testpilot.checks import catalog, check_spec, record_check


@pytest.fixture
def sample(tmp_path):
    workspace = Workspace.from_config(load_config({"workspace": str(tmp_path / "独立 项目")}, environ={}))
    workspace.init()
    pid = str(uuid4())
    project = workspace.init_project("example", pid)
    script = project / "tests/test_limit.py"
    script.write_text("raise RuntimeError('catalog must not import')", encoding="utf-8")
    return workspace, project, pid, script


def test_catalog_is_static(sample, capsys):
    ws, project, pid, script = sample
    spec = check_spec(project, pid, str(uuid4()), 1, "tests/test_limit.py::test_pages")
    report = ws.reports / "example/regression/proof"
    record = record_check(ws, project, spec, report, "passed")
    assert main(["regression", "example", "--project-id", pid, "--catalog", "--json",
                 "--workspace", str(ws.workspace)]) == 0
    assert json.loads(capsys.readouterr().out)["items"] == [record]
    assert not catalog(ws, project, str(uuid4()))["items"]
    script.write_text("raise AssertionError")
    assert catalog(ws, project, pid)["invalid"] == [spec["case_id"]]
    for node in ("tests/../test_limit.py::test_pages", "test_limit.py::test_pages",
                 "tests/test_limit.py::test_sample;command", "tests/test_limit.py", "/tmp/test_a.py::test_a"):
        with pytest.raises(ValueError):
            check_spec(project, pid, spec["case_id"], 1, node)


@pytest.mark.parametrize("body,node,status", [
    ("assert 1 == 1", "test_limit", "passed"),
    ("assert 1 == 2", "test_limit", "failed"),
    ("pytest.skip('skip')", "test_limit", None),
    ("raise RuntimeError('blocked')", "test_limit", None),
    ("assert True", "test_missing", None),
    ("assert n", "test_both", None),
])
def test_verify_independent(sample, body, node, status):
    import subprocess
    import sys

    ws, project, pid, script = sample
    cid = str(uuid4())
    script.write_text(f"""import pytest
def test_limit():
    {body}

@pytest.mark.parametrize('n', [1, 2])
def test_both(n):
    assert n

def test_limit_other():
    raise AssertionError('must never run')
""")
    args = [sys.executable, "-m", "testpilot", "regression", "example", "--project-id", pid, "--workspace",
            str(ws.workspace), "--url", "http://localhost", "--no-auth", "--verify-case", cid, "--revision", "1",
            "--node", "tests/test_limit.py::" + node]
    result = subprocess.run(args, text=True, capture_output=True, timeout=30)
    items = catalog(ws, project, pid)["items"]
    if status:
        assert len(items) == 1 and items[0]["outcome"] == status, result.stdout[-500:] + result.stderr[-300:]
        assert result.returncode == int(status == "failed")
    else:
        assert not items and result.returncode


def test_controlled_protocol(sample, monkeypatch):
    from io import BytesIO, StringIO
    from types import SimpleNamespace
    from testpilot.execution import wait_start
    from testpilot.regression import read_selection
    ws, project, pid, script = sample
    cfg = SimpleNamespace(configuration_id=str(uuid4()))
    args = SimpleNamespace(project="example", project_id=pid, execution_id=str(uuid4()))
    spec = check_spec(project, pid, str(uuid4()), 1, "tests/test_limit.py::test_limit")
    spec.pop("project_id")
    spec.pop("script")
    spec["verification_id"] = str(uuid4())
    payload = vars(args) | vars(cfg) | {"items": [spec]}

    def read(data):
        return read_selection(BytesIO(json.dumps(data).encode()+b"\n"), args, cfg)

    assert read(payload) == [spec]
    for change in ({"items":[]}, {"items":[spec,spec]}, {"configuration_id":str(uuid4())},
                   {"project_id":str(uuid4())}, {"command":"no"}, {"items":[spec | {"command":"extra"}]}):
        with pytest.raises(ValueError):
            read(payload | change)
    with pytest.raises(ValueError):
        read_selection(BytesIO(b" " * 1048577), args, cfg)
    monkeypatch.setattr("sys.stdin", StringIO(""))
    assert not wait_start(args.execution_id)
    ws.create_run_dir("example", "regression", args.execution_id)
    with pytest.raises(ValueError):
        ws.create_run_dir("example", "regression", args.execution_id)
    with pytest.raises(SystemExit):
        main(["regression", "example", "--selection", "-k", "fuzzy"])


def test_exact_checks_match_collection_before_execution():
    from types import SimpleNamespace
    from testpilot.checks import ExactChecks
    nodes = ["tests/test_a.py::test_pages", "tests/test_b.py::test_pages[1]"]
    for wanted, actual in [([], []), (nodes, []), (nodes, nodes[:1]), (nodes, nodes*2),
                            (nodes, nodes+["extra"]), (nodes, [nodes[0],nodes[0]])]:
        suite = ExactChecks([{"node": node} for node in wanted])
        session = SimpleNamespace(testsfailed=0,items=[SimpleNamespace(nodeid=n) for n in actual])
        with pytest.raises(pytest.exit.Exception):
            suite.pytest_collection_finish(session)
        assert not suite.collected


def run_selected(sample, specs, execution_id=None, expected=0):
    import subprocess
    import sys
    ws, project, pid, script = sample
    job = execution_id or str(uuid4())
    config = str(uuid4())
    args = [sys.executable, "-m", "testpilot", "regression", project.name, "--project-id", pid,
            "--workspace", str(ws.workspace), "--url", "http://localhost", "--no-auth",
            "--configuration-id", config, "--execution-id", job, "--wait-start", "--selection"]
    request = {"project_id":pid,"project":project.name,"configuration_id":config,"execution_id":job,
               "items":[{k:s[k] for k in ("case_id","verification_id","sha256","node","revision")} for s in specs]}
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        proc.stdin.write(json.dumps(request).encode() + f"\nSTART {job}\n".encode())
        proc.stdin.flush()
        proc.wait(timeout=30)
        output = proc.stdout.read().decode(errors="replace")
        assert proc.returncode == expected, output[-900:]
    run = ws.runs / project.name / "regression" / ("run-" + job)
    if expected > 1 and not (run / 'execution.json').is_file():
        return
    manifest = json.loads((run / "execution.json").read_bytes())
    return manifest, ws.reports / manifest["report_path"]


def register_node(sample, node):
    ws, project, pid, _ = sample
    spec = check_spec(project,pid,str(uuid4()),1,node)
    return record_check(ws,project,spec,ws.reports / "example/regression/proof","passed")


def test_controlled_multiple_files(sample):
    ws, project, pid, script = sample
    script.write_text("""import pytest
def test_pages():
    assert False
@pytest.mark.parametrize('n',[1,2])
def test_pages_exact(n):
    assert n==2
""")
    (script.parent / "test_other.py").write_text("def test_pages(): assert True")
    checks = [register_node(sample, node) for node in ("tests/test_other.py::test_pages",
                                                       "tests/test_limit.py::test_pages_exact[2]")]
    manifest, folder = run_selected(sample, checks)
    assert manifest["result"] == "passed"
    result = json.loads((folder / "regression.json").read_bytes())
    assert [x["case_id"] for x in result["items"]] == [x["case_id"] for x in checks]
    sentinel = project / "ran"
    script.write_text(f"def test_pages(): open({str(sentinel)!r},'w').close()")
    run_selected(sample, checks, expected=2)
    assert not sentinel.exists()


def test_managed_outcomes(sample):
    ws, project, pid, script = sample
    script.write_text("""import pytest
def test_ok(): assert True
def test_wrong(observe_value): assert observe_value('0',False,True)
def test_skip(): pytest.skip('token=secret')
def test_blocked(): raise RuntimeError('private-cookie')
def test_stop(): pytest.exit('exit')
""")
    entries = [register_node(sample, "tests/test_limit.py::test_" + name)
               for name in ("ok", "wrong", "skip", "blocked", "stop")]
    record, folder = run_selected(sample, entries[:4], expected=1)
    assert record["result"] == "failed" and record["phase"] == "finished"
    raw = (folder / "regression.json").read_text()
    rows = json.loads(raw)["items"]
    assert [r["outcome"] for r in rows] == ["passed", "failed", "skipped", "blocked"]
    assert "private-cookie" not in raw and "secret" not in raw
    assert rows[1]["observations"][0]["actual"] == "True"
    interrupted, partial = run_selected(sample, [entries[0], entries[4]], expected=2)
    assert interrupted["phase"] == "failed"
    assert json.loads((partial / "regression.json").read_bytes())["counts"]["not_run"] == 1
    assert not (project / "cases/explore" / (record["execution_id"]+".json")).exists()
    assert partial != folder
    assert (folder / ".testpilot-execution.json").exists()


def test_manifest_integrity_and_collision(sample):
    from datetime import datetime
    from testpilot.reporting import create_report_dir
    from testpilot.checks import digest

    ws, project, pid, script = sample
    script.write_text("def test_case(): assert True")
    check = register_node(sample, "tests/test_limit.py::test_case")
    manifest, report = run_selected(sample, [check])
    run = ws.runs / manifest["run_path"]
    assert manifest["version"] == 2 and manifest["mode"] == "regression"
    assert manifest["exit_code"] == 0
    assert digest(json.loads((run / "selection.json").read_bytes())) == manifest["selection_digest"]
    assert digest(json.loads((report / "regression.json").read_bytes())) == manifest["results_digest"]
    start = datetime.strptime(report.name[:15], "%Y%m%d-%H%M%S")
    other = create_report_dir(ws.reports, project.name, "regression", "selected", start)
    assert other != report and not (other / "regression.json").exists()
