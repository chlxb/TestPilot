"""Run all three CLI modes against a newly generated local project."""

import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import sys
import xml.etree.ElementTree as ET
from uuid import uuid4


ENGINE = Path(__file__).resolve().parents[1]


def test_external_workspace_modes(tmp_path, request):
    workspace = tmp_path / "测试 空间"
    projects = tmp_path / "外部 项目"
    second_volume = os.getenv("TP_VERIFY_VOLUME")
    if second_volume:
        volume_dir = Path(tempfile.mkdtemp(prefix="testpilot-", dir=second_volume)).resolve()
        request.addfinalizer(lambda: shutil.rmtree(volume_dir))
        assert volume_dir.stat().st_dev != tmp_path.stat().st_dev
        reports = volume_dir / "报告 文件"
    else:
        reports = tmp_path / "报告 文件"
    runs = tmp_path / "运行 文件"
    local = tmp_path / "登录 状态"
    try:
        projects_option = os.path.relpath(projects, ENGINE)
    except ValueError:  # Windows drives may differ.
        projects_option = str(projects)
    options = ["--workspace", str(workspace), "--projects-dir", projects_option,
               "--reports-dir", str(reports), "--runs-dir", str(runs), "--local-dir", str(local)]
    channel = os.getenv("TP_VERIFY_CHANNEL", "msedge" if os.name == "nt" else "chromium")
    env = {key: value for key, value in os.environ.items() if not key.startswith("TP_")}
    env["PYTHONPATH"] = str(ENGINE)

    def run(*args, expected=0):
        result = subprocess.run([sys.executable, "-m", "testpilot", *args, *options],
                                cwd=tmp_path, env=env, text=True, capture_output=True, timeout=90)
        assert result.returncode == expected, result.stdout + result.stderr
        return result.stdout

    run("workspace", "init")
    paths = json.loads(run("workspace", "check", "--json"))
    assert paths == {"workspace": str(workspace), "projects": str(projects), "reports": str(reports),
                     "runs": str(runs), "local": str(local), "status": "ok", "errors": []}
    project = projects / "demo"
    for folder in ("requirements", "cases", "tests", "pages", "site"):
        (project / folder).mkdir(parents=True)
    (project / "requirements/search.md").write_text("# 独立示例\n显示外部页面。", encoding="utf-8")
    (project / "cases/search.md").write_text("# S01\n验证实际页面与测试登录态。", encoding="utf-8")
    (project / "site/index.html").write_text('''<!doctype html><html><head><meta charset="utf-8">
<link rel="icon" href="data:,"><title>External workspace</title></head><body>
<h1>外部测试页面</h1><p id="result">loading</p><script>
fetch('data.json').then(r => r.json()).then(data => {
  document.querySelector('#result').textContent = data.message;
});</script></body></html>''', encoding="utf-8")
    (project / "site/data.json").write_text('{"message":"外部接口"}', encoding="utf-8")
    (project / "pages/sample.py").write_text('HEADING = "外部测试页面"\n', encoding="utf-8")
    (project / "conftest.py").write_text('''import pytest

@pytest.fixture
def project_marker():
    return "external fixture"
''', encoding="utf-8")
    (project / "tests/test_external.py").write_text('''from playwright.sync_api import expect
import os
from projects.demo.pages.sample import HEADING


def test_search_s01(page, entry, project_marker, tmp_path):
    assert project_marker == "external fixture"
    page.goto(entry)
    expect(page.get_by_role("heading")).to_have_text(HEADING)
    expect(page.locator("#result")).to_have_text("外部接口")
    expected = os.getenv("EXPECTED_COOKIE", "testpilot=external")
    assert page.evaluate("document.cookie") == expected
    (tmp_path / "run-marker.txt").write_text("isolated", encoding="utf-8")


def test_failure(page, entry):
    page.goto(entry)
    assert False, "intentional fixture failure"
''', encoding="utf-8")
    (project / "exploration.py").write_text('''def observe(page, actions):
    actions.append({"probe": "external", "title": page.title()})
''', encoding="utf-8")
    (project / "network.py").write_text('''def inspect_json(body, item, errors):
    item["adapter"] = body["message"]
''', encoding="utf-8")
    state = local / "demo/state.json"
    state.parent.mkdir()
    state.write_text(json.dumps({"cookies": [{"name": "testpilot", "value": "external",
        "domain": "127.0.0.1", "path": "/", "expires": -1, "httpOnly": False,
        "secure": False, "sameSite": "Lax"}], "origins": []}), encoding="utf-8")

    def execute(mode, *args, expected=0, count=1):
        stdout = run(mode, "demo", "--channel", channel, "--auth", "--url", "", *args, expected=expected)
        line = next(line for line in stdout.splitlines() if line.startswith("报告目录 "))
        out = Path(line.removeprefix("报告目录 "))
        assert out.parent == reports / "demo" / mode
        assert (out / "report.html").is_file()
        suite = ET.parse(out / "results.xml").find("testsuite")
        assert suite is not None and int(suite.attrib["tests"]) == count
        (out / "summary.md").write_text(f"{mode}：{expected}，{count} 项用例", encoding="utf-8")
        return out

    acceptance = execute("acceptance", "-k", "search", "--name", "external")
    exploration = execute("explore", "--name", "external")
    regression = execute("regression", "-k", "search", "--name", "external")
    assert "external" in acceptance.name and "external" in regression.name
    observed = json.loads((exploration / "explore.json").read_text(encoding="utf-8"))["pages"][0]
    assert observed["actions"][0]["probe"] == "external"
    assert any(item.get("adapter") == "外部接口" for item in observed["network"])
    assert (exploration / "page-1.png").is_file() and (exploration / "after.png").is_file()
    for mode in ("acceptance", "regression"):
        assert len(list((runs / "demo" / mode).glob("*/tmp/**/run-marker.txt"))) == 1
    assert list((runs / "demo/explore").glob("*/cache"))
    failure = execute("regression", "-k", "failure", expected=1)
    assert failure != regression
    assert list((failure / "evidence").rglob("*.png"))
    assert list((failure / "evidence").rglob("*.zip"))
    execute("regression", "-k", "nothing_matches", expected=5, count=0)
    # Optional project adapters are not required for generic exploration.
    (project / "exploration.py").unlink()
    (project / "network.py").unlink()
    generic = execute("explore", "--name", "generic")
    observed = json.loads((generic / "explore.json").read_text(encoding="utf-8"))["pages"][0]
    assert "actions" not in observed
    assert not any("adapter" in item for item in observed["network"])

    # Configurations share scripts while each loads a distinct cookie.
    (project / "exploration.py").write_text(
        'def observe(page, actions): actions.append({"cookie": page.evaluate("document.cookie")})',
        encoding="utf-8")
    a, b, missing = (str(uuid4()) for _ in range(3))
    for identifier, value in ((a, "first"), (b, "second")):
        target = state.parent / identifier / "state.json"
        target.parent.mkdir()
        data = json.loads(state.read_text(encoding="utf-8"))
        data["cookies"][0]["value"] = value
        target.write_text(json.dumps(data), encoding="utf-8")
        status = json.loads(run("auth", "status", "demo", "--configuration-id", identifier, "--json"))
        assert status["auth_state"] == "available"
        assert status["asset_path"] == f"demo/{identifier}/state.json"
        env["EXPECTED_COOKIE"] = f"testpilot={value}"
        execute("acceptance", "-k", "search", "--configuration-id", identifier)
        execute("regression", "-k", "search", "--configuration-id", identifier)
        observed = json.loads((execute("explore", "--configuration-id", identifier) / "explore.json").read_text())["pages"][0]
        assert observed["actions"][0]["cookie"] == f"testpilot={value}"
    env["EXPECTED_COOKIE"] = ""
    execute("regression", "-k", "search", "--configuration-id", a, "--no-auth")
    before = set(reports.rglob("report.html"))
    run("regression", "demo", "--configuration-id", missing, "--auth", "--url", "", expected=2)
    assert set(reports.rglob("report.html")) == before
