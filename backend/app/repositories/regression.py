"""Frozen regression selections and live formal-case checks."""
from hashlib import sha256
import json

from app.core.errors import ProjectError

KEYS = ("case_id", "revision", "node", "sha256", "verification_id")


def checksum(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(raw.encode()).hexdigest()


def selection(items):
    return [{k: row["binding"][k] for k in KEYS} for row in items]


def snapshots(db, task_id):
    return [json.loads(row[0]) for row in db.execute(
        "SELECT snapshot FROM regression_items WHERE task_id=? ORDER BY position", (task_id,))]


def resolve(db, pid, ids, checks, versions=None):
    unavailable = []
    selected = []
    for cid in ids:
        case = db.execute("""SELECT f.*,b.verification FROM formal_cases f
                    LEFT JOIN case_bindings b ON (b.project_id,b.case_id)=(f.project_id,f.id)
                    WHERE f.project_id=? AND f.id=?""", (pid,cid)).fetchone()
        check = checks.get(cid)
        if not case:
            raise ProjectError(404, "case_not_found", "正式用例不存在或不属于当前项目")
        if versions is not None and versions.get(cid) != case["version"]:
            unavailable.append(f"{cid} 版本已更新")
        elif (not case["verification"] or not check or json.loads(case["verification"]) != check
              or check["revision"] != case["revision"] or check["project_id"] != pid):
            unavailable.append(f'{json.loads(case["content"])["title"]} 需要重新验证并关联')
        else:
            selected.append(json.loads(case["content"]) | {"case_id":cid, "revision":case["revision"],
                            "case_version":case["version"], "binding":check})
    if unavailable:
        raise ProjectError(409, "selection_expired", "整批已阻止，请核对 " + "、".join(unavailable))
    if not selected or len({c["binding"]["node"] for c in selected}) != len(selected):
        raise ProjectError(409, "invalid_selection", "检查清单为空或存在重复节点")
    return selected
