import hashlib
import json
from pathlib import Path

from .errors import OperationError
from .workspace import is_link


def digest(value):
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()


def confined(root, relative):
    path = Path(relative)
    if path.anchor or not path.parts or ".." in path.parts or ":" in str(path):
        raise OperationError("越界路径")
    current = root
    for part in path.parts:
        current = current / part
        if is_link(current) or not current.resolve().is_relative_to(root.resolve()):
            raise OperationError("路径越界或含链接")
    return current
