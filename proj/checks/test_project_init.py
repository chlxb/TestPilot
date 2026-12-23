from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest

from testpilot.config import load_config
from testpilot.workspace import ProjectInitError, Workspace


@pytest.fixture
def workspace(tmp_path):
    engine = tmp_path / "引擎"
    engine.mkdir()
    config = load_config({"projects": "../外部 项目"}, engine_root=engine, environ={})
    workspace = Workspace.from_config(config)
    workspace.init()
    return workspace


def test_init_and_retry(workspace):
    project_id = str(uuid4())
    project = workspace.init_project("ifec", project_id)
    assert project == workspace.projects / "ifec"
    assert all((project / folder).is_dir() for folder in ("requirements", "cases", "tests", "pages"))
    original = project / "tests/existing.py"
    original.write_text("original", encoding="utf-8")
    (project / "pages").rmdir()
    assert workspace.init_project("ifec", project_id) == project
    assert original.read_text(encoding="utf-8") == "original"
    assert (project / "pages").is_dir()
    with pytest.raises(ProjectInitError, match="归属"):
        workspace.init_project("ifec", str(uuid4()))


def test_partial_failure(workspace, monkeypatch):
    project_id = str(uuid4())
    mkdir = Path.mkdir

    def fail(path, *args, **kwargs):
        if path.name == "cases":
            raise PermissionError
        return mkdir(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "mkdir", fail)
        with pytest.raises(ProjectInitError):
            workspace.init_project("ifec", project_id)
    assert (workspace.projects / "ifec/requirements").is_dir()
    assert (workspace.init_project("ifec", project_id) / "cases").is_dir()


@pytest.mark.parametrize("name", ["../ifec", "IFEC", "", "a/b"])
def test_invalid_code(workspace, name):
    with pytest.raises(ProjectInitError):
        workspace.init_project(name, str(uuid4()))
    assert not list(workspace.projects.iterdir())


def test_existing_and_link(workspace, tmp_path):
    old = workspace.projects / "old"
    old.mkdir()
    (old / "original.txt").write_text("old", encoding="utf-8")
    (workspace.projects / "occupied").touch()
    with pytest.raises(ProjectInitError):
        workspace.init_project("old", str(uuid4()))
    with pytest.raises(ProjectInitError):
        workspace.init_project("occupied", str(uuid4()))
    try:
        (workspace.projects / "linked").symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("系统不允许创建符号链接")
    with pytest.raises(ProjectInitError):
        workspace.init_project("linked", str(uuid4()))
    assert (old / "original.txt").read_text(encoding="utf-8") == "old"
    assert not (tmp_path / "requirements").exists()


def test_concurrent_ids(workspace):
    def run(project_id):
        try:
            workspace.init_project("ifec", project_id)
            return project_id
        except ProjectInitError:
            return None
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, [str(uuid4()) for _ in range(4)]))
    winners = [item for item in results if item]
    assert len(winners) == 1
    assert json.loads((workspace.projects / "ifec/.testpilot-project.json").read_text())["project_id"] == winners[0]


def test_cli_project(workspace):
    root = Path(__file__).resolve().parents[1]
    project_id = str(uuid4())
    env = {key: value for key, value in os.environ.items() if not key.startswith("TP_")}
    args = [sys.executable, "-m", "testpilot", "project", "init", "ifec", "--project-id", project_id,
            "--json", "--workspace", str(workspace.workspace), "--projects-dir", str(workspace.projects)]
    result = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True, check=True)
    info = json.loads(result.stdout)
    assert info["project_id"] == project_id and info["projects"] == str(workspace.projects)
    assert info["asset_path"] == "ifec" and info["status"] == "ok"
    args[args.index(project_id)] = str(uuid4())
    result = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True)
    assert result.returncode != 0 and json.loads(result.stdout)["errors"][0]["code"] == "project_conflict"
