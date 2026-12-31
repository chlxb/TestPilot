"""Project-scoped transfer of immutable requirement originals."""
import hashlib
import json
import os
import re
import sys
import tempfile
from uuid import UUID

from testpilot.core.config import ConfigError
from testpilot.core.workspace import Workspace, is_link

MAX_BYTES = 20 * 1024 * 1024


def transfer(ws, code, project_id, asset_id, action, expected, stream):
    if (action not in ("put", "read") or not code or not project_id or not asset_id
            or str(UUID(asset_id)) != asset_id or str(UUID(project_id)) != project_id
            or not re.fullmatch("[0-9a-f]{64}", expected or "")):
        raise ValueError
    ws.check()
    ws.verify_project(code, project_id)
    root = ws.project(code)
    folder = root
    for segment in ("requirements", "managed", asset_id):
        folder = folder / segment
        if is_link(folder):
            raise ValueError
        if action == "put" and segment != "requirements":
            folder.mkdir(exist_ok=True)
        if not folder.is_dir() or not folder.resolve().is_relative_to(root.resolve()):
            raise ValueError
    target = folder / "original"
    if is_link(target):
        raise ValueError
    if action == "put":
        publish(folder, target, stream, expected)
    if not target.is_file() or target.stat().st_nlink != 1:
        raise ValueError
    with target.open("rb") as source:
        data = source.read(MAX_BYTES + 1)
    if not 0 < len(data) <= MAX_BYTES or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError
    return {"status": "ok", "project": code, "project_id": project_id, "asset_id": asset_id,
            "relative": target.relative_to(ws.projects).as_posix(), "size": len(data), "sha256": expected}, data


def publish(folder, target, stream, expected):
    # A retry can reuse an identical original but cannot replace another writer's file.
    temp = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    try:
        digest = hashlib.sha256()
        with temp:
            while chunk := stream.read(65536):
                if temp.tell() + len(chunk) > MAX_BYTES:
                    raise ValueError
                digest.update(chunk)
                temp.write(chunk)
            if not temp.tell() or digest.hexdigest() != expected:
                raise ValueError
            temp.flush()
            os.fsync(temp.fileno())
        try:
            os.link(temp.name, target)
        except FileExistsError:
            if is_link(target):
                raise ValueError
    finally:
        os.unlink(temp.name)


def command(args, config):
    try:
        meta, data = transfer(Workspace.from_config(config), args.project_code, args.project_id,
                              args.asset_id, args.project, args.sha256, sys.stdin.buffer)
        # Header is bounded ASCII JSON followed by exactly size bytes for reads.
        sys.stdout.buffer.write(json.dumps(meta).encode("ascii") + b"\n")
        if args.project == "read":
            sys.stdout.buffer.write(data)
        return 0
    except (ConfigError, ValueError, OSError):
        print(json.dumps({"status": "error", "code": "material_unavailable"}))
        return 2
