"""Platform exploration and standalone exploration have separate entry points."""
from pathlib import Path


def test_skill_protocol():
    folder = Path(__file__).resolve().parents[1]/".agents/skills/testpilot-explore"
    skill = (folder/"SKILL.md").read_text(encoding="utf-8")
    automatic, standalone = skill.split("## 独立 CLI", 1)
    assert "平台自动执行" in automatic and "receipt" in automatic
    assert "relay.py" not in skill and "claim" not in automatic
    assert "workspace check" in standalone and "exploration.py" in standalone
