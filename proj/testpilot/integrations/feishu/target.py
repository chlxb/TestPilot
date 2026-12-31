from dataclasses import dataclass
import re

from testpilot.core.errors import OperationError as ProbeError


@dataclass(frozen=True, repr=False)
class Settings:
    app_id: str
    secret: str
    label: str
    table: str
    base: str
    node: str
    probe_field: str = ""


def base_token(value):
    if (not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9]+", value)
            or value.startswith(("tbl", "vew"))):
        raise ProbeError("Base 标识无效，请核对多维表格 app_token")
    return value
