import pytest

from testpilot.requirements import AcceptanceCase, Requirement


def test_acceptance_sources(tmp_path):
    doc = tmp_path / "login.md"
    with pytest.raises(FileNotFoundError, match="login.md"):
        Requirement.load(doc)
    doc.write_text("租户可选", encoding="utf-8")
    for value in ("租户可选", doc):
        case = AcceptanceCase("login", Requirement.load(value), ("不填租户",), "平台租户")
        assert case.requirement.text == "租户可选"
    with pytest.raises(ValueError):
        Requirement.load(" ")
