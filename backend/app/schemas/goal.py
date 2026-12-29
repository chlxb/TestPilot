import re
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator


SECRET = re.compile(
    r"(?i)(?:password|passwd|pwd|token|secret|cookie|sessionid|api[_-]?key|授权码|密码|账号|手机号|验证码)\s*[:=：]\s*\S+"
    r"|bearer\s+\S+|[\w.+-]+@[\w.-]+\.\w+|(?<!\d)1[3-9]\d{9}(?!\d)"
)


def origin(url):
    decoded = unquote(unquote(url))
    parts = urlsplit(url)
    if (not parts.hostname or parts.scheme not in ("https", "http") or parts.username is not None
            or "\\" in decoded or any(ord(c) <= 32 for c in url) or SECRET.search(decoded)
            or re.search(r"(?i)[?&#](?:code|auth|state|session|ticket|jwt|access_token)=", decoded)):
        raise ValueError("请输入无敏感信息的 HTTP(S) 地址")
    return parts.scheme, parts.hostname, parts.port if parts.port is not None else (443 if parts.scheme == "https" else 80)


class Standard(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    rid: str = Field(min_length=1, max_length=80)
    version: int = Field(ge=1)
    criterion: str = Field(min_length=1, max_length=80)


class WriteScope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    label: str = Field(min_length=1, max_length=80)
    path: str = Field(pattern=r"^/[\w./-]+$", max_length=300)
    object: str = Field(pattern=r"^[\w-]{1,64}$")


class Goal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    url: str = Field(min_length=1, max_length=2048)
    objective: str = Field(min_length=1, max_length=3000)
    expected: str = Field(default="", max_length=3000)
    constraints: str = Field(default="", max_length=2000)
    standards: list[Standard] = Field(default_factory=list, max_length=30)
    identity: str = Field(default="", pattern=r"^[a-zA-Z0-9_-]{0,40}$")
    auth_actions: list[str] = Field(default_factory=list, max_length=4)
    grant: WriteScope | None = None
    anonymous: bool = False

    @model_validator(mode="after")
    def validate_goal(self):
        if not self.objective.strip():
            raise ValueError("请填写探索目标")
        origin(self.url)
        if self.auth_actions and not self.identity:
            raise ValueError("请选择本机测试身份")
        if self.grant and (self.grant.object not in self.grant.path.split("/") or ".." in self.grant.path):
            raise ValueError("授权路径须包含测试对象")
        if SECRET.search(" ".join([self.objective, self.constraints, self.expected])):
            raise ValueError("请移除敏感信息，仅使用本机测试身份引用")
        if len({(s.rid, s.criterion) for s in self.standards}) != len(self.standards):
            raise ValueError("标准选择重复")
        return self
