import os
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file_encoding="utf-8", extra="ignore", str_strip_whitespace=True
    )

    server_host: str = Field(min_length=1)
    server_port: int = Field(default=8800, ge=1, le=65535)
    api_prefix: str = Field(pattern=r"^/[\w-]+(/[\w-]+)*$")
    app_debug: bool = False
    server_reload: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    workspace_root: Path
    database_path: Path
    log_dir: Path
    engine_root: Path
    material_count: int = Field(20, ge=1, le=100)
    material_bytes: int = Field(20 * 1024**2, ge=1, le=20 * 1024**2)
    material_total: int = Field(80 * 1024**2, ge=1, le=500 * 1024**2)
    task_timeout_seconds: int = Field(default=1800, gt=0)

    @field_validator("workspace_root", "database_path", "log_dir", "engine_root", mode="before")
    @classmethod
    def resolve_path(cls, value: str) -> Path:
        if not value.strip() or "\x00" in value:
            raise ValueError("无效路径")
        return (ROOT / value.strip()).resolve()


def load_settings(directory: Path = ROOT) -> Settings:
    mode = os.getenv("APP_ENV", "development")
    if mode not in {"development", "production"}:
        raise ValueError("APP_ENV 仅支持 development 或 production")
    files = (".env", ".env.local", f".env.{mode}", f".env.{mode}.local")
    try:
        return Settings(_env_file=tuple(directory / name for name in files))
    except ValidationError as exc:
        fields = ", ".join(str(error["loc"][0]).upper() for error in exc.errors())
        raise ValueError(f"请检查配置字段 {fields}") from None
