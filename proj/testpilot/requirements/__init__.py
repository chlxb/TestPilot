"""Inputs used when preparing acceptance cases from local text requirements."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Requirement:
    source: str
    text: str

    @classmethod
    def load(cls, value: str | Path):
        source = str(value) if isinstance(value, Path) else "text"
        text = value.read_text(encoding="utf-8-sig") if isinstance(value, Path) else value
        if not text.strip():
            raise ValueError(f"需求内容为空: {source}")
        return cls(source, text)


@dataclass(frozen=True)
class AcceptanceCase:
    case_id: str
    requirement: Requirement
    steps: tuple[str, ...]
    expected: str

    def __post_init__(self):
        if not self.case_id.strip() or not self.steps or not all(s.strip() for s in self.steps) or not self.expected.strip():
            raise ValueError("用例需要编号、操作步骤和预期结果")
