"""Offline instruction checks. Cases can also be used for manual agent evaluation."""
import json
from pathlib import Path
import re

import pytest

CHECKS = Path(__file__).resolve().parent
SKILLS = CHECKS.parent / ".agents/skills"
CASES = [case for p in CHECKS.glob("*/skill_cases.json") for case in json.loads(p.read_text(encoding="utf8"))]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["input"])
def test_contract(case):
    name = "testpilot-" + case["skill"]
    directory = SKILLS / name
    entry = (directory / "SKILL.md").read_text(encoding="utf8")
    assert "name: " + name in entry and "description: " in entry
    for path in re.findall(r"\((references/[^)]+)\)", entry):
        assert (directory / path).read_text(encoding="utf8").strip()
    assert all(term in entry for term in case["expected"])
    assert case["input"] not in entry
    assert not list(directory.rglob("skill_cases.json"))
