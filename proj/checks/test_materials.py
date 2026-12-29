import hashlib
from io import BytesIO
import json
import subprocess
import sys
from uuid import uuid4

import pytest
from testpilot.materials import transfer
from testpilot.workspace import Workspace
from testpilot.config import load_config, ENGINE_ROOT, ConfigError


@pytest.fixture
def sample(tmp_path):
    ws = Workspace.from_config(load_config({"workspace": str(tmp_path / "中文 资产")}, engine_root=ENGINE_ROOT))
    ws.init()
    pid = str(uuid4())
    ws.init_project("trial", pid)
    return ws, pid, str(uuid4())


def test_protocol(sample):
    ws, pid, aid = sample
    data = "聊天".encode()
    digest = hashlib.sha256(data).hexdigest()
    args = [sys.executable, "-m", "testpilot", "materials"]
    for op in ["put", "read", "put", "unknown"]:
        cmd = [*args, op, "trial", "--project-id", pid, "--asset-id", aid,
               "--sha256", digest, "--workspace", str(ws.workspace), "--json"]
        r = subprocess.run(cmd, input=data if op == "put" else b"", cwd=ENGINE_ROOT, capture_output=True)
        header, _, body = r.stdout.partition(b"\n")
        result = json.loads(header)
        if op == "unknown":
            assert r.returncode == 2 and result["status"] == "error"
        else:
            assert r.returncode == 0 and result["asset_id"] == aid and result["project_id"] == pid
            assert result["relative"] == f"trial/requirements/managed/{aid}/original"
            assert body == (data if op == "read" else b"")


def test_interruption_and_identity(sample):
    ws, pid, aid = sample
    old = ws.projects / "trial/requirements/手工.txt"
    old.write_bytes(b"old")
    data = b"source"
    digest = hashlib.sha256(data).hexdigest()
    with pytest.raises(ValueError):
        transfer(ws, "trial", pid, aid, "put", digest, BytesIO(b"truncated"))
    assert not list(old.parent.rglob("original"))
    meta, _ = transfer(ws, "trial", pid, aid, "put", digest, BytesIO(data))
    with pytest.raises(ValueError):
        transfer(ws, "trial", pid, aid, "put", hashlib.sha256(b"x").hexdigest(), BytesIO(b"x"))
    for owner, asset in [(str(uuid4()), aid), (pid, "../other")]:
        with pytest.raises((ValueError, ConfigError)):
            transfer(ws, "trial", owner, asset, "read", digest, None)
    assert transfer(ws, "trial", pid, aid, "read", digest, None)[1] == data
    target = ws.projects / meta["relative"]
    target.write_bytes(b"changed")
    with pytest.raises(ValueError):
        transfer(ws, "trial", pid, aid, "read", digest, None)
    assert old.read_bytes() == b"old"
    assert not list(ws.reports.rglob("*")) and not list(ws.runs.rglob("*"))


def test_link_and_missing_workspace(sample, tmp_path):
    ws, pid, aid = sample
    folder = ws.projects / "trial/requirements/managed"
    try:
        folder.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("需要本机创建目录链接权限")
    for code in ("trial", "../trial"):
        with pytest.raises((ConfigError, ValueError)):
            transfer(ws, code, pid, aid, "put", hashlib.sha256(b"x").hexdigest(), BytesIO(b"x"))
    assert not (tmp_path / aid).exists()
    other = Workspace.from_config(load_config({"workspace": str(tmp_path / "empty")}, engine_root=ENGINE_ROOT))
    with pytest.raises(ConfigError):
        transfer(other, "trial", pid, aid, "read", "0"*64, None)
    assert not (tmp_path / "empty").exists()
