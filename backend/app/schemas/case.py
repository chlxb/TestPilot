from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CandidateCase(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True, str_min_length=1)

    title: str
    path: str
    kind: Literal["interaction", "finding", "navigation"]
    steps: str
    expected: str
    observed: str
    outcome: Literal["matched", "mismatch"]
    scenario_key: str | None = Field(default=None, pattern=r"^[\w.-]{1,80}$")
    module: str | None = Field(default=None, pattern=r"^[\w.-]{1,80}$")
    types: list[str] = Field(default_factory=list, max_length=16)
    page: int = Field(ge=1, le=30)


class CaseBundle(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    version: Literal[1]
    project_id: str
    task_id: str
    cases: list[CandidateCase]


class CaseDraft(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True, str_min_length=1)

    title: str = Field(max_length=500)
    steps: str = Field(max_length=8000)
    expected: str = Field(max_length=8000)
    module: str = Field(max_length=80)
    types: list[str] = Field(max_length=16)


class ReviewCommand(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    action: Literal["edit", "approve", "return", "reject", "restore", "submit", "link"]
    version: int = Field(ge=1)
    draft: CaseDraft | None = None
    reason: str = Field(default="", max_length=1000)
    related_id: str | None = None
    related_version: int | None = Field(default=None, ge=1)


class BindingCommand(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    case_version: int = Field(ge=1)
    verification_id: str = Field(min_length=36, max_length=36)
