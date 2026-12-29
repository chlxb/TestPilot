"""Binary protocol with the project's independent testpilot CLI."""
import hashlib
import json
import subprocess

from app.core.errors import ProjectError

MAX_SIZE = 20 * 1024 * 1024


def transfer(engine, project, asset, body=None):
    write = body is not None
    code, pid = project["code"], project["id"]
    aid, digest, size = asset["id"], asset["digest"], asset["size"]
    if not 0 < size <= MAX_SIZE or (write and (len(body) != size or hashlib.sha256(body).hexdigest() != digest)):
        raise ProjectError(422, "invalid_material", "资料内容与清单不一致")
    workspace = engine.checked_workspace()
    args = [str(engine.python), "-m", "testpilot", "materials", "put" if write else "read",
            code, "--project-id", pid, "--asset-id", aid, "--sha256", digest, "--json", *workspace.arguments()]
    try:
        response = subprocess.run(args, cwd=engine.root, env=engine.environment(), input=body or b"",
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  timeout=engine.timeout, check=True)
        header, delimiter, data = response.stdout.partition(b"\n")
        relative = f"{code}/requirements/managed/{aid}/original"
        if not delimiter or len(header) > 2048 or json.loads(header) != {
            "status": "ok", "project_id": pid, "project": code, "asset_id": aid,
            "relative": relative, "size": size, "sha256": digest
        }:
            raise ValueError
        if write and not data:
            return relative
        if not write and len(data) == size and hashlib.sha256(data).hexdigest() == digest:
            return data
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    raise ProjectError(503, "material_unavailable", "原件不可用，请检查工作空间、项目归属和资料完整性后重试")
