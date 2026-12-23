import os
import subprocess
import sys

import httpx
import pytest

from app.core.config import ROOT, Settings, load_settings
from app.main import create_app


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    for key in ["APP_ENV", *Settings.model_fields]:
        monkeypatch.delenv(key.upper(), raising=False)
    for name in (".env", ".env.development", ".env.production"):
        (tmp_path / name).write_bytes((ROOT / name).read_bytes())
    return tmp_path


def test_order(isolated, monkeypatch):
    files = [".env", ".env.local", ".env.development", ".env.development.local"]
    for i, name in enumerate(files):
        with (isolated / name).open("a") as f:
            f.write(f"\nSERVER_PORT={9000+i}\n")
    monkeypatch.setenv("SERVER_PORT", "9100")
    assert load_settings(isolated).server_port == 9100
    monkeypatch.delenv("SERVER_PORT")
    for i in reversed(range(4)):
        assert load_settings(isolated).server_port == 9000 + i
        if i:
            (isolated / files[i]).unlink()


@pytest.mark.parametrize("mode", [None, "development", "production"])
def test_mode_and_paths(mode, isolated, monkeypatch):
    if mode:
        monkeypatch.setenv("APP_ENV", mode)
    before = load_settings(isolated)
    monkeypatch.chdir(isolated)
    assert before == load_settings(isolated)
    assert before.workspace_root == ROOT.parent / "workspace"
    assert before.server_host == "127.0.0.1"
    assert before.app_debug == before.server_reload == (mode != "production")


@pytest.mark.parametrize("key,value", [
    ("APP_ENV", "unknown"), ("SERVER_PORT", "0"), ("SERVER_PORT", "65536"),
    ("API_PREFIX", ""), ("WORKSPACE_ROOT", ""), ("APP_DEBUG", "invalid"),
])
def test_invalid_start(key, value):
    result = subprocess.run(
        [sys.executable, "-m", "app.main"], cwd=ROOT, capture_output=True,
        env={**os.environ, key: value, "LOG_DIR": "PRIVATE_MARKER"}, timeout=10,
    )
    assert result.returncode != 0 and key.encode() in result.stderr
    assert b"PRIVATE_MARKER" not in result.stderr


def test_missing_field(isolated):
    (isolated / ".env").write_text("SERVER_PORT=8000")
    with pytest.raises(ValueError, match="API_PREFIX"):
        load_settings(isolated)


@pytest.mark.anyio
async def test_health(monkeypatch, isolated):
    monkeypatch.setattr("app.main.load_settings", lambda: load_settings(isolated))
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
