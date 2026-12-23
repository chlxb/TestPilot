import os
import sys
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
    (tmp_path / "projects/demo").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(os, "environ", os.environ.copy())
    os.environ.pop("TP_URL", None)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["testpilot", *args])
        return cli.main()

    return run


@pytest.mark.parametrize("args", [
    ["acceptance", "demo", "--name", "search"],
    ["explore", "demo", "-k", "search"],
    ["regression", "demo", "--name", "../bad"],
])
def test_rejected_before_run(run_cli, args, monkeypatch):
    monkeypatch.setattr(pytest, "main", lambda flags: pytest.fail("不应启动测试"))
    with pytest.raises(SystemExit) as error:
        run_cli(*args)
    assert error.value.code == 2
    assert not Path("reports").exists()


@pytest.mark.parametrize("mode,args,topic", [
    ("acceptance", ["-k", "search"], "selected"),
    ("acceptance", ["-k", "search", "--name", "product-search"], "product-search"),
    ("explore", [], "entry"),
    ("regression", [], "full"),
    ("regression", ["-k", "a or b"], "selected"),
])
def test_cli_reports(run_cli, monkeypatch, capsys, mode, args, topic):
    def check_flags(flags):
        out = Path(os.environ["TP_REPORT"])
        assert out.is_dir() and out.parent == Path.cwd() / "reports/demo" / mode
        assert out.name.endswith("_" + topic)
        assert capsys.readouterr().out.strip() == f"报告目录 {out}"
        for option, filename in [("--html", "report.html"), ("--junitxml", "results.xml"),
                                 ("--output", "evidence")]:
            assert Path(flags[flags.index(option) + 1]) == out / filename
        assert Path(flags[0]) == Path("checks/explore.py" if mode == "explore" else "projects/demo/tests")
        assert ("-k" in flags) == ("-k" in args)
        if "-k" in args:
            assert flags[flags.index("-k") + 1] == args[args.index("-k") + 1]
        return 5

    monkeypatch.setattr(pytest, "main", check_flags)
    assert run_cli(mode, "demo", *args) == 5
