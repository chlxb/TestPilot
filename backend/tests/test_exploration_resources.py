from pathlib import Path
import shutil

import pytest

from app.adapters.engine.codex import Explorer
from app.core.errors import ProjectError


def test_resource_boundary(tmp_path, monkeypatch):
    monkeypatch.setattr("app.adapters.engine.codex.shutil.which", lambda _: "stub")
    root = tmp_path / "engine"
    skills = root / ".agents/skills"
    shutil.copytree(Path(__file__).resolve().parents[2] / "proj/.agents/skills", skills)
    folder = skills / "testpilot-explore/references"
    session = Explorer(root)
    initial = session.digest
    for path in [folder / "workflow.md", skills / "testpilot-defect-submit/SKILL.md"]:
        path.write_text("unrelated", encoding="utf8")
    assert Explorer(root).digest == initial
    common = folder / "common.md"
    common.write_text("changed", encoding="utf8")
    assert Explorer(root).digest != initial == session.digest
    assert "changed" not in session.instructions
    for content in (b" ", b"\xff"):
        common.write_bytes(content)
        with pytest.raises(ProjectError):
            Explorer(root)
    common.rename(tmp_path / "backup")
    with pytest.raises(ProjectError):
        Explorer(root)
    original = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda p, **kw: tmp_path / "backup" if p == common else original(p, **kw))
    with pytest.raises(ProjectError):
        Explorer(root)


def test_default_restricted_process(monkeypatch):
    import json
    from unittest.mock import Mock
    from app.adapters.engine.decisions import default_provider

    monkeypatch.setattr("app.adapters.engine.codex.shutil.which", lambda _: "stub")
    proc = Mock()
    proc.poll.return_value = 0
    proc.process.stdout = proc.process.stderr = None
    process = Mock(return_value=proc)
    monkeypatch.setattr("app.adapters.engine.codex.ManagedProcess", process)
    session = default_provider(Path(__file__).resolve().parents[2] / "proj")
    packet = dict(receipt=f"trial:{session.digest}:1", command={"op": "finish"})
    proc.process.communicate.return_value = (json.dumps(packet).encode(), b"")
    session.start({"id": "trial"}, {"seq": 1, "page": "untrusted-text"}, lambda _: True)
    session.reader.join(3)
    assert session.poll() == [packet["command"]]
    args = process.call_args.args[0]
    assert {"--no-subagents", "read-only", "shell_tool", "unified_exec"} <= set(args)
    assert "untrusted-text" not in str(args)
    assert b"untrusted-text" in proc.process.communicate.call_args.args[0]
    proc.terminate.assert_called_once()
