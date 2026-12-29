from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

BrowserChannel = Literal["default", "chromium", "chrome", "msedge"]
AuthMode = Literal["anonymous", "storage_state"]
AuthState = Literal["anonymous", "available", "missing", "invalid", "unavailable"]


class ConfigurationFields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @field_validator("name", mode="before", check_fields=False)
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("url", check_fields=False)
    @classmethod
    def validate_url(cls, value):
        if value is None:
            return value
        try:
            parts = urlsplit(value)
            valid = (parts.scheme in ("http", "https") and parts.hostname
                     and parts.username is None and parts.password is None
                     and not any(char.isspace() or ord(char) < 32 for char in value)
                     and (parts.port is None or 1 <= parts.port <= 65535))
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("请输入合法 HTTP 或 HTTPS URL，不含账号密码")
        return value


class ConfigurationCreate(ConfigurationFields):
    name: str = Field(min_length=1)
    url: str
    browser_channel: BrowserChannel = "default"
    auth_mode: AuthMode = "anonymous"
    description: str = ""


class ConfigurationUpdate(ConfigurationFields):
    name: str | None = Field(default=None, min_length=1)
    url: str | None = None
    browser_channel: BrowserChannel | None = None
    auth_mode: AuthMode | None = None
    description: str | None = None

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set or any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("请提供有效的配置字段")
        return self


class ConfigurationResponse(BaseModel):
    id: str
    project_id: str
    name: str
    url: str
    browser_channel: BrowserChannel
    auth_mode: AuthMode
    description: str
    created_at: str
    updated_at: str


class AuthStatusResponse(BaseModel):
    configuration_id: str
    auth_mode: AuthMode
    auth_state: AuthState
    asset_path: str | None
