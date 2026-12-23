import re
from datetime import datetime
from itertools import count
from pathlib import Path


def report_topic(mode: str, keyword: str | None, name: str | None) -> str:
    if name is not None:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError("--name 主题仅支持小写英文字母和数字，单词间可用单个连字符")
        return name
    if mode == "explore":
        return "entry"
    return "selected" if mode == "acceptance" or keyword else "full"


def create_report_dir(root: Path, project: str, mode: str, topic: str, started: datetime) -> Path:
    parent = root / project / mode
    parent.mkdir(parents=True, exist_ok=True)
    base = f"{started:%Y%m%d-%H%M%S}_{topic}"
    for index in count(1):
        path = parent / (base if index == 1 else f"{base}_{index}")
        try:
            path.mkdir()
        except FileExistsError:
            continue
        return path
