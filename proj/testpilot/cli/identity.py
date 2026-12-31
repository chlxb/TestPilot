import json
from uuid import UUID

from testpilot.core.workspace import is_link
from testpilot.core.errors import OperationError as ProbeError


def owner(workspace, project):
    marker = workspace.project(project) / ".testpilot-project.json"
    if is_link(marker.parent) or is_link(marker):
        raise ProbeError("项目归属路径无效")
    try:
        project_id = str(UUID(str(json.loads(marker.read_text(encoding="utf-8"))["project_id"])))
    except (ValueError, OSError, TypeError, KeyError):
        raise ProbeError("无法读取项目归属标记") from None
    workspace.verify_project(project, project_id)
    return project_id
