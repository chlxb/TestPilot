from pathlib import Path


def test_skill_protocol():
    folder = Path(__file__).resolve().parents[1] / ".agents/skills/testpilot-explore/references"
    automatic = (folder / "platform.md").read_text(encoding="utf8")
    standalone = (folder / "workflow.md").read_text(encoding="utf8")
    assert "平台自动执行" in automatic and "receipt" in automatic
    assert "relay.py" not in automatic and "claim" not in automatic
    assert "workspace check" in standalone and "exploration.py" in standalone
    assert "feishu bug" not in automatic + standalone
