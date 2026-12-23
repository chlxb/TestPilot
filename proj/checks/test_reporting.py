import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pytest

from testpilot import __main__ as cli
from testpilot.reporting import create_report_dir, report_topic


@pytest.mark.parametrize("mode,keyword,name,expected", [
    ("acceptance", "search", None, "selected"),
    ("regression", "a or b", None, "selected"),
    ("regression", None, None, "full"),
    ("explore", None, None, "entry"),
    ("acceptance", "search", "product-search2", "product-search2"),
])
def test_topic(mode, keyword, name, expected):
    assert report_topic(mode, keyword, name) == expected


@pytest.mark.parametrize("name", ["", "../login", "Login Page", "a--b", "-a", "a-", "a_b", "a\\b"])
def test_invalid_topic(name):
    with pytest.raises(ValueError, match="--name"):
        report_topic("explore", None, name)


def test_unique_reports(tmp_path):
    old = tmp_path / "demo/20261221-120000-123456/report.html"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"original")

    def allocate():
        return create_report_dir(tmp_path, "demo", "acceptance", "login", datetime(2026, 12, 22, 9, 30))

    with ThreadPoolExecutor(max_workers=2) as pool:
        paths = [pool.submit(allocate) for _ in range(2)]
    parent = tmp_path / "demo/acceptance"
    assert {p.result() for p in paths} == {parent / f"20261222-093000_login{s}" for s in ("", "_2")}
    assert allocate() == parent / "20261222-093000_login_3"
    assert old.read_bytes() == b"original"


def test_parent_error(tmp_path):
    (tmp_path / "demo").touch()
    with pytest.raises(OSError):
        create_report_dir(tmp_path, "demo", "explore", "entry", datetime(2026, 12, 22))


@pytest.fixture
def run_cli(tmp_path, monkeypatch):
    from testpilot.config import load_config
    from testpilot.workspace import Workspace

    engine = tmp_path / "engine"
    engine.mkdir()
    for key in list(os.environ):
        if key.startswith("TP_"):
            monkeypatch.delenv(key)
    monkeypatch.setattr(cli, "ROOT", engine)
    monkeypatch.chdir(tmp_path)
    workspace = Workspace.from_config(load_config({"reports": "../报告 目录"}, engine_root=engine))
    workspace.init()
    (workspace.projects / "demo/tests").mkdir(parents=True)
    (workspace.projects / "demo/site").mkdir()

    def run(*args):
        return cli.main([*args, "--reports-dir", "../报告 目录"])

    return run, workspace, engine


@pytest.mark.parametrize("args", [
    ["acceptance", "demo", "--name", "search"],
    ["explore", "demo", "-k", "search"],
    ["regression", "demo", "--name", "../bad"],
    ["regression", "demo", "--url", "http://not-allowed"],
    ["regression", "unknown", "--url", "not-a-url"],
    ["regression", "missing", "--url", "http://example.test"],
])
def test_rejected_before_run(run_cli, args, monkeypatch):
    run, workspace, _ = run_cli
    monkeypatch.setattr(pytest, "main", lambda flags: pytest.fail("不应启动测试"))
    with pytest.raises(SystemExit) as error:
        run(*args)
    assert error.value.code == 2
    assert not list(workspace.reports.iterdir())
    assert not list(workspace.runs.iterdir())


@pytest.mark.parametrize("mode,args,topic", [
    ("acceptance", ["-k", "search"], "selected"),
    ("acceptance", ["-k", "search", "--name", "product-search"], "product-search"),
    ("explore", [], "entry"),
    ("regression", [], "full"),
    ("regression", ["-k", "a or b"], "selected"),
])
def test_cli_reports(run_cli, monkeypatch, capsys, mode, args, topic):
    run, workspace, engine = run_cli
    def check_flags(flags):
        out = Path(os.environ["TP_REPORT"])
        assert out.is_dir() and out.parent == workspace.reports / "demo" / mode
        assert out.name.endswith("_" + topic)
        assert capsys.readouterr().out.strip() == f"报告目录 {out}"
        for option, filename in [("--html", "report.html"), ("--junitxml", "results.xml"),
                                 ("--output", "evidence")]:
            assert Path(flags[flags.index(option) + 1]) == out / filename
        assert Path(flags[0]) == (engine / "checks/explore.py" if mode == "explore" else workspace.projects / "demo/tests")
        assert Path(flags[flags.index("-c") + 1]) == engine / "pyproject.toml"
        basetemp = Path(flags[flags.index("--basetemp") + 1])
        assert basetemp.parent.parent == workspace.runs / "demo" / mode
        assert f"cache_dir={basetemp.parent / 'cache'}" in flags
        assert ("-k" in flags) == ("-k" in args)
        if "-k" in args:
            assert flags[flags.index("-k") + 1] == args[args.index("-k") + 1]
        return 5

    monkeypatch.setattr(pytest, "main", check_flags)
    assert run(mode, "demo", *args) == 5
    assert "TP_REPORT" not in os.environ
