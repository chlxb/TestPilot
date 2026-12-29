from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.goal import Goal

TaskState = Literal["awaiting_claim", "queued", "running", "cancelling", "completed", "failed", "cancelled", "interrupted"]
TaskResult = Literal["no_findings", "findings", "unavailable", "passed", "failed", "incomplete", "no_execution"]


class RequestIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    request_id: str

    @field_validator("request_id")
    @classmethod
    def valid_uuid(cls, value):
        if str(UUID(value)) != value:
            raise ValueError("需要规范 UUID")
        return value


class RerunRequest(RequestIdentity):
    confirmation: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class TaskCreate(RequestIdentity):
    configuration_id: str
    name: str = Field(min_length=1)
    mode: Literal["explore","regression","goal_explore"] = "explore"
    goal: Goal | None = None
    case_ids: list[str] = Field(default_factory=list, max_length=500)
    versions: dict[str,int] = Field(default_factory=dict)
    confirmation: str | None = None
    headed: bool = False
    page_limit: int | None = Field(default=1, ge=1, le=30)

    @model_validator(mode="after")
    def valid_scope(self):
        if self.mode == "goal_explore":
            if not self.goal or {"page_limit","case_ids","versions","confirmation"} & self.model_fields_set:
                raise ValueError("请填写探索目标并移除巡检或回归参数")
            self.page_limit = None
            return self
        if "goal" in self.model_fields_set:
            raise ValueError("当前模式不接受探索目标")
        if self.mode == "explore":
            if self.page_limit is None or {"case_ids","versions","confirmation"} & self.model_fields_set:
                raise ValueError("探索参数无效")
            return self
        if "page_limit" in self.model_fields_set:
            raise ValueError("回归不接受探索页数")
        self.page_limit = None
        self.case_ids = list(dict.fromkeys(self.case_ids))
        if not self.case_ids or set(self.versions) != set(self.case_ids):
            raise ValueError("请确认有效清单和版本")
        for key in self.case_ids:
            if str(UUID(key)) != key or self.versions[key] < 1:
                raise ValueError("用例版本无效")
        return self

    @field_validator("name", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class TaskResponse(BaseModel):
    id: str
    project_id: str
    configuration_id: str
    rerun_of: str | None
    name: str
    mode: str
    goal: dict | None = None
    page_limit: int | None
    cases: list[dict] = Field(default_factory=list)
    counts: dict[str,int] | None = None
    headed: bool
    project_code: str
    project_name: str
    configuration_name: str
    url: str
    browser_channel: str
    auth_mode: str
    state: TaskState
    result: TaskResult | None
    diagnostic_code: str | None
    diagnostic_message: str | None
    exit_code: int | None
    created_at: str
    started_at: str | None
    finished_at: str | None
    updated_at: str
    cancel_requested_at: str | None
    actual_browser_channel: str | None
    report_path: str | None
    report_completeness: Literal["complete", "partial"] | None
    pages: int | None
    issue_count: int | None
