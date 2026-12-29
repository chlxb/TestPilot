import json
from hashlib import sha256
from pathlib import Path
import stat

from app.adapters.engine.execution import safe_path
from app.core.errors import ProjectError
from app.schemas.case import CaseBundle


def case_directory(workspace, project):
    try:
        root = Path(workspace.projects)
        marker = safe_path(root, f'{project["code"]}/.testpilot-project.json')
        if not stat.S_ISREG(marker.stat().st_mode) or json.loads(marker.read_text(encoding="utf-8")) != {
            "project": project["code"], "project_id": project["id"]
        }:
            raise ValueError
        return safe_path(root, f'{project["code"]}/cases/explore')
    except (ValueError, OSError):
        raise ProjectError(409, "case_workspace_changed", "项目资产归属无法确认，请检查工作空间") from None


def read_candidates(directory, task):
    file = safe_path(directory, task["id"] + ".json")
    if not stat.S_ISREG(file.stat().st_mode):
        raise ValueError
    if file.stat().st_size > 8_000_000:
        raise ValueError("候选文件超出大小限制")
    raw = file.read_bytes()
    if task["mode"] == "goal_explore" and sha256(raw).hexdigest()!=task["goal_digest"]:
        raise ValueError("目标探索候选与已封存清单不符")
    bundle = CaseBundle.model_validate_json(raw)
    if bundle.task_id != task["id"] or bundle.project_id != task["project_id"]:
        raise ValueError
    return bundle.cases


def verified_checks(engine, project, workspace=None):
    """Query only the engine's static registry. Never forward a client path or expression."""
    from hashlib import sha256
    import re
    from uuid import UUID

    ws = workspace or engine.checked_workspace()
    case_directory(ws, project)
    payload = engine._call(["regression", project["code"], "--project-id", project["id"],
                            "--catalog", "--json", *ws.arguments()])
    engine._require_ok(payload)
    items = {}
    try:
        if (payload["project_id"] != project["id"] or not isinstance(payload["items"], list)
                or not isinstance(payload["invalid"], list)):
            raise ValueError
        for item in payload["items"]:
            cid = item["case_id"]
            node = item["node"]
            filename, _, label = node.partition("::")
            if (set(item) != {"case_id", "revision", "project_id", "node", "script", "sha256",
                              "outcome", "verification_id", "report"}
                    or item["project_id"] != project["id"] or str(UUID(cid)) != cid or cid in items
                    or type(item["revision"]) is not int or item["revision"] < 1
                    or str(UUID(item["verification_id"])) != item["verification_id"]
                    or item["outcome"] not in ("passed", "failed")
                    or not re.fullmatch(r"tests/(?:[\w-]+/)*test_[\w-]+\.py", filename)
                    or item["script"] != filename
                    or not re.fullmatch(r"(?:Test\w*::)?test_\w+(?:\[[\w.-]+\])?", label)
                    or not re.fullmatch(re.escape(project["code"]) + r"/regression/\d{8}-\d{6}_[a-z0-9-]+(?:_\d+)?",
                                        item["report"])):
                raise ValueError
            source = safe_path(Path(ws.projects), project["code"] + "/" + filename)
            if not stat.S_ISREG(source.stat().st_mode) or sha256(source.read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError
            items[cid] = item
        return items
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        raise ProjectError(409, "invalid_verification", "检查验证记录或项目资产已变化，请重新验证") from None
