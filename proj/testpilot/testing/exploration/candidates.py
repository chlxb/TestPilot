"""Build reviewable exploration cases from recorded checks and browser findings."""
import json
from pathlib import Path
import re
import tempfile

from testpilot.core.workspace import is_link


def candidates(pages):
    recorded = False
    for index, page in enumerate(pages, start=1):
        for action in page.get("actions", []):
            if not isinstance(action, dict) or action.get("outcome") not in ("matched", "mismatch"):
                continue
            fields = ("title", "steps", "expected", "observed", "outcome", "path")
            if all(isinstance(action.get(key), str) and action[key].strip() for key in fields):
                case = {key: action[key] for key in fields}
                case["path"] = case["path"].split("?", 1)[0] or "/"
                for key in ("scenario_key", "module"):
                    value = action.get(key)
                    if isinstance(value, str) and re.fullmatch(r"[\w.-]{1,80}", value):
                        case[key] = value
                labels = action.get("types")
                if isinstance(labels, list):
                    case["types"] = list(dict.fromkeys(
                        tag for tag in labels if isinstance(tag, str) and re.fullmatch(r"[\w.-]{1,40}", tag)
                    ))[:16]
                recorded = True
                yield case | {"kind": "interaction", "page": index}
        issues = page.get("issues", [])
        resource = None
        if len(issues) == 1 and isinstance(issues[0], str):
            resource = re.match(r"^(/[\w./-]+) Failed to load resource: .*status of ([45]\d\d)\b", issues[0])
        if resource:
            path, status = resource.groups()
            yield {"title": f"页面资源 {path} 可正常加载", "path": page["path"], "kind": "finding",
                   "steps": f"在新浏览器上下文打开来源报告第 {index} 页，检查 {path} 的网络响应。",
                   "expected": "浏览器成功加载该资源。", "observed": f"{path} 返回 HTTP {status}。",
                   "outcome": "mismatch", "page": index}
        elif issues:
            yield {"title": f"复核第 {index} 页的运行异常", "path": page["path"], "kind": "finding",
                   "steps": f"使用来源任务的配置访问第 {index} 页，检查控制台与网络请求。",
                   "expected": "页面资源加载成功，控制台无错误，接口无异常响应。",
                   "observed": f"记录到 {len(page['issues'])} 条异常，详见来源报告的第 {index} 页。",
                   "outcome": "mismatch", "page": index}
    if pages and not recorded and not any(page.get("issues") for page in pages):
        yield {"title": "探索入口与站内链接可访问性", "path": pages[0]["path"], "kind": "navigation",
               "steps": f"打开配置入口，按来源报告中的顺序访问采集到的 {len(pages)} 个页面。",
               "expected": "所有访问均在授权站点内完成，页面已渲染且未采集到控制台或网络异常。",
               "observed": f"已采集 {len(pages)} 个页面，采样期间未记录异常。",
               "outcome": "matched", "page": 1}


def goal_cases(scenarios, entry):
    for item in scenarios:
        if item.get("outcome") not in ("matched","mismatch") or not item.get("expected") or not item.get("evidence"):
            continue
        action = dict(item, scenario_key="goal."+item["id"],path=entry,
                      steps=item.get("precondition","") + " · " + item["steps"])
        yield from candidates([{"actions":[action], "path":entry, "issues":[]}])


def save_candidates(project: Path, project_id: str, execution_id: str, pages: list, *, scenarios=None, entry="/"):
    folder = project / "cases" / "explore"
    if any(is_link(p) for p in (project, folder.parent, folder)):
        raise ValueError("用例目录包含链接")
    folder.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "project_id": project_id, "task_id": execution_id, "cases": list(candidates(pages) if scenarios is None else goal_cases(scenarios,entry))}
    stream = tempfile.NamedTemporaryFile(dir=folder, mode="w", encoding="utf-8", delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
        import hashlib
        digest = hashlib.sha256(temp.read_bytes()).hexdigest()
        temp.replace(folder / f"{execution_id}.json")
        return digest
    finally:
        temp.unlink(missing_ok=True)
