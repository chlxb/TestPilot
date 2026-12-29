import json
from pathlib import Path
from uuid import uuid4

import pytest

from testpilot import __main__ as cli
from testpilot.config import ConfigError, load_config
from testpilot.workspace import Workspace


def test_auth_status(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    local = tmp_path / "中文 登录态"
    options = ["--local-dir", str(local)]
    a, b = str(uuid4()), str(uuid4())
    workspace = Workspace.from_config(load_config({"local": str(local)}, engine_root=tmp_path, environ={}))

    def query(identifier, expected="missing"):
        assert cli.main(["auth", "status", "sample", "--configuration-id", identifier, "--json", *options]) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["auth_state"] == expected
        assert result["asset_path"] == f"sample/{identifier}/state.json"
        assert "secret" not in json.dumps(result)
        return result

    query(a)
    assert not local.exists()
    state, _ = workspace.auth_status("sample", a)
    state.parent.mkdir(parents=True)
    state.write_text("invalid")
    query(a, "invalid")
    state.write_text('{"cookies":[],"origins":[]}', encoding="utf-8")
    query(a, "available")
    query(b)
    assert not (local / "sample" / b).exists()
    original = Path.read_text

    def denied(path, *args, **kwargs):
        if path == state:
            raise PermissionError("secret")
        return original(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", denied)
        query(a, "invalid")
    assert state.read_text() == '{"cookies":[],"origins":[]}'
    target = tmp_path / "outside"
    target.write_text("secret")
    state.unlink()
    try:
        state.symlink_to(target)
    except OSError:
        pytest.skip("symlink unavailable")
    with pytest.raises(ConfigError):
        workspace.auth_status("sample", a)
    assert cli.main(["auth", "status", "sample", "--configuration-id", a, "--json", *options]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "error"
    assert target.read_text() == "secret"
    assert cli.main(["auth", "status", "sample", "--configuration-id", "invalid", "--json", *options]) == 2
    assert json.loads(capsys.readouterr().out)["errors"][0]["field"] == "TP_CONFIGURATION_ID"


def test_configuration_runtime_restores_environment(tmp_path, monkeypatch):
    import os
    from testpilot.runtime import run_environment
    from testpilot.fixtures import browser_context_args

    old, selected = str(uuid4()), str(uuid4())
    monkeypatch.setenv("TP_CONFIGURATION_ID", old)
    config = load_config({"workspace": str(tmp_path), "configuration_id": selected, "auth": True},
                         engine_root=tmp_path, environ={})
    workspace = Workspace.from_config(config)
    state, _ = workspace.auth_status("sample", selected)
    state.parent.mkdir(parents=True)
    state.write_text('{"cookies":[],"origins":[]}', encoding="utf-8")
    with run_environment(config, workspace, "sample", workspace.reports, 1):
        assert os.environ["TP_CONFIGURATION_ID"] == selected
        assert browser_context_args.__wrapped__({})["storage_state"] == str(state)
    assert os.environ["TP_CONFIGURATION_ID"] == old
