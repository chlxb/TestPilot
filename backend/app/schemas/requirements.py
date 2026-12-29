from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Original(Command):
    name: str = Field(min_length=1, max_length=255)
    kind: Literal["text", "txt", "md", "png", "jpg", "jpeg", "pdf", "docx"]
    size: int = Field(gt=0, strict=True)
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    replaces: UUID | None = None
    note: str = Field("", max_length=1000)

    @field_validator("name")
    @classmethod
    def safe_name(cls, name):
        if name in (".", "..") or any(c in name for c in "/\\:") or not name.isprintable():
            raise ValueError("文件名无效")
        return name


class Batch(Command):
    request_id: UUID
    batch_id: UUID | None = None
    base: int = Field(0, ge=0)
    title: str = Field("", max_length=250)
    origin: str = Field("", max_length=1000)
    items: list[Original] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_version(self):
        if bool(self.batch_id) != bool(self.base):
            raise ValueError("补传必须提供批次与版本")
        return self


class Citation(Command):
    batch_id: UUID
    version: int = Field(gt=0)
    source: UUID
    location: str = Field(min_length=1, max_length=500)
    excerpt: str = Field("", max_length=2000)


class Criterion(Command):
    id: UUID
    condition: str = Field("", max_length=3000)
    expected: str = Field("", max_length=3000)
    sources: list[Citation] = Field(default_factory=list, max_length=50)


class Question(Command):
    id: UUID
    text: str = Field(min_length=1, max_length=3000)
    answer: str = Field("", max_length=3000)
    sources: list[Citation] = Field(default_factory=list, max_length=50)
    affected: list[UUID] = Field(default_factory=list, max_length=200)


class Draft(Command):
    title: str = Field("", max_length=250)
    module: str = Field("", max_length=100)
    description: str = Field("", max_length=16000)
    origin: str = Field("", max_length=1000)
    sources: list[Citation] = Field(min_length=1, max_length=100)
    criteria: list[Criterion] = Field(default_factory=list, max_length=200)
    questions: list[Question] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def unique_items(self):
        keys = {x.id for x in self.criteria}
        if (len(self.criteria) != len(keys) or len({x.id for x in self.questions}) != len(self.questions)
                or any(set(q.affected)-keys for q in self.questions)):
            raise ValueError("条目标识重复或问题引用不完整")
        return self


class Edit(Command):
    base: int = Field(ge=1)
    document: Draft


class Decision(Command):
    base: int = Field(ge=1)
    action: Literal["submit", "return", "confirm", "approve", "revise", "archive"]
    criterion: UUID | None = None
    reason: str = Field("", max_length=1000)


Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]


class Reading(Command):
    source: UUID
    status: Literal["read", "partial", "unread"]
    reason: str = Field("", max_length=1000)

    @model_validator(mode="after")
    def reason_needed(self):
        if self.status != "read" and not self.reason:
            raise ValueError("请注明读取问题")
        return self


class Evidence(Command):
    source: UUID
    location: str = Field(min_length=1, max_length=500)
    excerpt: str = Field("", max_length=2000)


class ProposedCriterion(Command):
    key: Key
    condition: str = Field(min_length=1, max_length=3000)
    expected: str = Field(min_length=1, max_length=3000)
    sources: list[Evidence] = Field(min_length=1, max_length=50)


class Doubt(Command):
    text: str = Field(min_length=1, max_length=3000)
    sources: list[UUID] = Field(min_length=1, max_length=50)


class Suggestion(Command):
    key: Key
    title: str = Field(min_length=1, max_length=250)
    module: str = Field("", max_length=100)
    description: str = Field(min_length=1, max_length=16000)
    sources: list[Evidence] = Field(min_length=1, max_length=100)
    criteria: list[ProposedCriterion] = Field(max_length=200)
    questions: list[Doubt] = Field(max_length=200)

    @model_validator(mode="after")
    def validate_keys(self):
        if len(set(x.key for x in self.criteria)) != len(self.criteria) or not (self.criteria or self.questions):
            raise ValueError("检查重复或缺少标准与问题")
        return self


class Submission(Command):
    schema_version: Literal[1]
    project_id: UUID
    batch_id: UUID
    manifest_version: int = Field(gt=0)
    submission_id: UUID
    readings: list[Reading] = Field(min_length=1, max_length=500)
    suggestions: list[Suggestion] = Field(max_length=50)

    @model_validator(mode="after")
    def validate_manifest(self):
        for rows, key in [(self.suggestions,"key"),(self.readings,"source")]:
            if len({getattr(x,key) for x in rows}) != len(rows):
                raise ValueError("清单标识重复")
        return self


class Adopt(Command):
    action: Literal["accept","ignore"]
    target: UUID | None = None
    base: int = Field(0,ge=0)
    document: Draft | None = None


class Link(Command):
    action: Literal["link","unlink","review"]
    base: int = Field(gt=0)
    criterion: UUID
    case_id: UUID
    case_version: int = Field(gt=0)
