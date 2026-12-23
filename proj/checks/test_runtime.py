import importlib
import json
import os
import sys
from pathlib import Path

import pytest

from testpilot import __main__ as cli
from testpilot.config import load_config
from testpilot.fixtures import browser_context_args
from testpilot.runtime import run_environment
from testpilot.workspace import Workspace


@pytest.fixture
def engine(tmp_path, monkeypatch):
    root = tmp_path / "engine"
    root.mkdir()
    monkeypatch.setattr(cli, "ROOT", root)
    for key in list(os.environ):
        if key.startswith("TP_"):
            monkeypatch.delenv(key)
    return root


def test_workspace_commands(engine, capsys):
    options = ["--workspace", "../中文 空间", "--reports-dir", "../另一个 报告"]
    assert cli.main(["workspace", "check", "--json", *options]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "error"
    assert not Path(result["workspace"]).exists()
    assert cli.main(["workspace", "init", *options]) == 0
    capsys.readouterr()
    assert cli.main(["workspace", "check", "--json", *options]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "ok"
    assert result["projects"] == str(engine.parent / "中文 空间/projects")
    assert result["reports"] == str(engine.parent / "另一个 报告")
    assert not list(Path(result["reports"]).iterdir())
    assert cli.main(["workspace", "check", "--json", "--workspace", ""]) == 2
    assert json.loads(capsys.readouterr().out)["errors"][0]["field"] == "TP_WORKSPACE"


def test_empty_workspace_never_reads_history(engine, capsys):
    old = engine / "projects/demo/tests"
    old.mkdir(parents=True)
    (old / "test_old.py").write_text("raise RuntimeError('history')", encoding="utf-8")
    assert cli.main(["workspace", "init"]) == 0
    with pytest.raises(SystemExit) as error:
        cli.main(["regression", "demo"])
    assert error.value.code == 2
    assert str(engine.parent / "workspace/projects/demo") in capsys.readouterr().err
    assert not list((engine.parent / "workspace/reports").iterdir())


def test_project_namespace_and_environment_are_scoped(engine):
    old_sys_path = sys.path[:]
    for number in (1, 2):
        config = load_config({"projects": f"../外部 项目 {number}"}, engine_root=engine, environ={})
        workspace = Workspace.from_config(config)
        workspace.init()
        pages = workspace.projects / "demo/pages"
        pages.mkdir(parents=True)
        (pages / "sample.py").write_text(f"VALUE = {number}", encoding="utf-8")
        with run_environment(config, workspace, "demo", workspace.reports, 1):
            module = importlib.import_module("projects.demo.pages.sample")
            assert module.VALUE == number
            assert Path(os.environ["TP_PROJECT_DIR"]) == pages.parent
        assert "projects.demo.pages.sample" not in sys.modules
        assert sys.path == old_sys_path
        assert "TP_PROJECT_DIR" not in os.environ


@pytest.mark.parametrize("auth,exists,expected", [(True, True, True), (False, True, False), (True, False, False)])
def test_login_state(engine, auth, exists, expected):
    old = engine / ".local/demo/state.json"
    old.parent.mkdir(parents=True)
    old.write_text("old", encoding="utf-8")
    config = load_config({"local": "../外部 登录态", "auth": auth}, engine_root=engine, environ={})
    workspace = Workspace.from_config(config)
    workspace.init()
    state = workspace.local / "demo/state.json"
    if exists:
        state.parent.mkdir()
        state.write_text('{"cookies":[],"origins":[]}', encoding="utf-8")
    with run_environment(config, workspace, "demo", workspace.reports, 1):
        result = browser_context_args.__wrapped__({"viewport": None})
    assert result.get("storage_state") == (str(state) if expected else None)
