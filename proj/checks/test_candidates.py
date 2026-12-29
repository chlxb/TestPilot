from uuid import uuid4
import json

import pytest

from testpilot.candidates import candidates, save_candidates
from checks.explore import display_path


def test_explore_route_preserves_hash_path_only():
    assert display_path("https://example.test/?id=1#/assets/cases?task=private") == "/#/assets/cases"
    assert display_path("https://example.test/search?q=private#section") == "/search"


def test_case_candidates_are_grounded_and_scoped(tmp_path):
    project = tmp_path / "项目 1"
    project_id, task = str(uuid4()), str(uuid4())
    check = {"title": "过滤", "steps": "输入搜索条件", "expected": "展示匹配项",
             "observed": "匹配 1 行", "outcome": "matched", "path": "/#/projects", "cookie": "private"}
    pages = [{"path": "/", "issues": [], "actions": [check, {"probe": "legacy"}]},
             {"path": "/b", "issues": ["private"]}]
    save_candidates(project, project_id, task, pages)
    raw = (project / "cases" / "explore" / f"{task}.json").read_text(encoding="utf-8")
    payload = json.loads(raw)
    assert payload["project_id"] == project_id and payload["task_id"] == task
    assert [case["kind"] for case in payload["cases"]] == ["interaction", "finding"]
    assert payload["cases"][1]["page"] == 2
    assert "private" not in raw
    assert len(list(candidates([{"path": "/a"}, {"path": "/b"}]))) == 1


def test_resource_error_records_path_and_status_only():
    error = "/missing.png Failed to load resource: the server responded with a status of 404 (Not Found)"
    case, = candidates([{"path": "/", "issues": [error]}])
    assert case["observed"] == "/missing.png 返回 HTTP 404。"
    assert case["outcome"] == "mismatch"


def test_linked_case_directory_is_rejected(tmp_path):
    folder = tmp_path / "cases"
    target = tmp_path / "other"
    target.mkdir()
    try:
        folder.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("当前环境无法创建链接")
    with pytest.raises(ValueError):
        save_candidates(tmp_path, str(uuid4()), str(uuid4()), [])
    assert not list(target.iterdir())


def test_optional_classification_hints():
    action = dict(title="页数", steps="输入 0", expected="拒绝", observed="已拒绝",
                  path="/#/execution/explore?key=secret", outcome="matched", cookie="secret")
    legacy, = candidates([{"actions": [action]}])
    assert legacy["steps"] == "输入 0" and legacy["expected"] == "拒绝"
    assert "scenario_key" not in legacy
    action.update(scenario_key="page.range", module="探索测试", types=["边界值", "边界值", "输入校验", None])
    current, = candidates([{"actions": [action]}])
    assert current["types"] == ["边界值", "输入校验"]
    assert current["module"] == "探索测试" and current["scenario_key"] == "page.range"
    assert "secret" not in str(current)
