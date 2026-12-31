from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
from threading import Barrier
from uuid import uuid4

import pytest

from testpilot import __main__ as cli, feishu, feishu_http
from testpilot.config import load_config
from testpilot.workspace import Workspace


@pytest.fixture
def api(tmp_path, monkeypatch):
    for key in list(os.environ):
        if key.startswith("TP_"):
            monkeypatch.delenv(key)
    root = tmp_path / "engine"
    root.mkdir()
    monkeypatch.setattr(cli, "ROOT", root)
    workspace = Workspace.from_config(load_config({}, engine_root=root))
    workspace.init()
    workspace.init_project("ifec", str(uuid4()))
    (root / ".env.feishu").write_text(
        "TP_FEISHU_APP_ID=cli_example\nTP_FEISHU_APP_SECRET=privateSecret\n"
        "TP_FEISHU_IFEC_TABLE_NAME=Bug 管理\nTP_FEISHU_IFEC_TABLE_ID=tblXYZ\n"
        "TP_FEISHU_IFEC_APP_TOKEN=basePrivate\n", encoding="utf-8")
    calls = []
    replies = {
        "internal": {"code": 0, "tenant_access_token": "privateBearer"},
        "get_node": {"code": 0, "data": {"node": {"obj_type": "bitable", "obj_token": "basePrivate"}}},
        "records": {"code": 0, "data": {"record": {"record_id": "recABC"}}},
    }

    class Connection:
        status = 200

        def __init__(self, host, timeout):
            assert host == "open.feishu.cn" and timeout > 0

        def request(self, method, path, body, headers):
            self.key = path.split("?")[0].split("/")[-1]
            calls.append((method, path, json.loads(body) if body else None))
            if self.key != "internal":
                assert headers["Authorization"] == "Bearer privateBearer"

        def getresponse(self):
            return self

        def getheader(self, name, default):
            return "20261222ABCDEF012345"

        def read(self):
            result = replies[self.key]
            if isinstance(result, BaseException):
                raise result
            return json.dumps(result).encode()

        def close(self):
            pass

    monkeypatch.setattr(feishu_http, "HTTPSConnection", Connection)
    return calls, replies, workspace.local


def run(*args):
    return cli.main(["feishu", "probe", "ifec", *args])


def test_project_isolation(api, monkeypatch, capsys):
    calls, _, _ = api
    workspace = Workspace.from_config(load_config({}, engine_root=cli.ROOT))
    workspace.init_project("other", str(uuid4()))
    prefix = "TP_FEISHU_OTHER_"
    for key, value in {"TABLE_NAME": "问题", "TABLE_ID": "tblOther", "APP_TOKEN": "otherBase"}.items():
        monkeypatch.setenv(prefix + key, value)
    args = ["feishu", "probe", "other"]
    assert cli.main(args) != 0
    monkeypatch.setenv(prefix + "APP_ID", "cli_other")
    assert cli.main(args) != 0
    monkeypatch.setenv(prefix + "APP_SECRET", "otherSecret")
    assert cli.main(args) != 0
    assert not calls
    monkeypatch.setenv(prefix + "PROBE_FIELD", "问题摘要")
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "问题摘要" in out and "Bug 描述" not in out
    trial = out.split("--commit ")[-1].strip()
    assert cli.main([*args, "--commit", trial]) == 0
    assert calls[0][2]["app_id"] == "cli_other"
    assert "/otherBase/tables/tblOther/" in calls[-1][1]
    assert list(calls[-1][2]["fields"]) == ["问题摘要"]


def test_partial_project_credentials_do_not_mix_with_legacy(api, monkeypatch):
    monkeypatch.setenv("TP_FEISHU_IFEC_APP_ID", "cli_override")
    assert run() != 0
    assert not api[0]


def preview(capsys):
    assert run() == 0
    out = capsys.readouterr().out
    assert "Bug 管理 (tblXYZ)" in out and "ifec" in out
    trial = re.search(r"--commit ([a-f0-9-]+)", out)[1]
    assert f"【TestPilot 联调测试，请忽略】IFEC 单条写入验证 {trial}" in out
    return trial


def wiki(monkeypatch):
    monkeypatch.setenv("TP_FEISHU_IFEC_APP_TOKEN", "")
    monkeypatch.setenv("TP_FEISHU_IFEC_WIKI_URL", "https://example.feishu.cn/wiki/nodeXYZ?table=tblXYZ&view=vewABC")


def test_direct(api, capsys):
    calls, _, local = api
    trial = preview(capsys)
    assert not calls
    assert run("--commit", trial) == 0
    out = capsys.readouterr().out
    assert "recABC" in out and trial in out
    assert run("--commit", trial) != 0
    assert len(calls) == 2
    assert calls[-1] == ("POST", "/open-apis/bitable/v1/apps/basePrivate/tables/tblXYZ/records",
                         {"fields": {"Bug 描述": f"【TestPilot 联调测试，请忽略】IFEC 单条写入验证 {trial}"}})
    for file in (local / "feishu-probes").iterdir():
        assert "private" not in file.read_text().lower()


@pytest.mark.parametrize("key,value", [("TABLE_ID", "tblOther"), ("APP_TOKEN", "different"),
                                       ("APP_TOKEN", "cli_wrong"), ("TABLE_ID", "vewWrong")])
def test_target_guard(api, capsys, monkeypatch, key, value):
    trial = preview(capsys)
    monkeypatch.setenv("TP_FEISHU_IFEC_" + key, value)
    assert run("--commit", trial) != 0
    assert run("--commit", str(uuid4())) != 0
    assert run("--commit", "../other") != 0
    assert not api[0]


def test_wiki(api, capsys, monkeypatch):
    calls, replies, _ = api
    wiki(monkeypatch)
    trial = preview(capsys)
    assert calls[-1] == ("GET", "/open-apis/wiki/v2/spaces/get_node?token=nodeXYZ", None)
    assert len(calls) == 2
    replies["get_node"]["data"]["node"]["obj_token"] = "anotherBase"
    assert run("--commit", trial) != 0
    replies["get_node"]["data"]["node"]["obj_type"] = "docx"
    assert run() != 0
    replies["get_node"] = {"code": 403}
    assert run() != 0
    assert "Base" in capsys.readouterr().err
    assert not any(path.endswith("/records") for _, path, _ in calls)


def test_invalid_configuration(api, capsys, monkeypatch):
    wiki(monkeypatch)
    monkeypatch.setenv("TP_FEISHU_IFEC_APP_TOKEN", "nodeXYZ")
    assert run() != 0
    monkeypatch.setenv("TP_FEISHU_APP_SECRET", "")
    assert run() != 0
    with pytest.raises(SystemExit):
        run("--secret", "privateSecret")
    assert "privateSecret" not in capsys.readouterr().err
    assert not api[0]


@pytest.mark.parametrize("stage,result,message", [
    ("internal", {"code": 999, "msg": "privateSecret"}, "应用鉴权"),
    ("records", {"code": 1254045, "msg": "privateBearer"}, "字段"),
    ("records", {"code": 1254302, "msg": "privateSecret"}, "表授权"),
    ("records", TimeoutError("privateSecret"), "结果未确认"),
    ("records", KeyboardInterrupt(), "结果未确认"),
    ("records", {"code": 0, "data": {"record": {}}}, "结果未确认"),
    ("records", {"code": False}, "结果未确认"),
])
def test_failure(api, capsys, caplog, stage, result, message):
    calls, replies, _ = api
    trial = preview(capsys)
    replies[stage] = result
    assert run("--commit", trial) != 0
    if stage == "records":
        assert run("--commit", trial) != 0
    out, err = capsys.readouterr()
    assert message in err and not out
    assert "private" not in (err + caplog.text).lower()
    assert len(calls) == (1 if stage == "internal" else 2)


def test_concurrent(api, capsys, monkeypatch):
    trial = preview(capsys)
    barrier = Barrier(2)
    original = feishu.authenticate

    def synchronize(target):
        barrier.wait(timeout=5)
        return original(target)

    monkeypatch.setattr("testpilot.feishu_probe.authenticate", synchronize)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: run("--commit", trial), range(2)))
    assert sorted(results) == [0, 1]
    assert sum(path.endswith("/records") for _, path, _ in api[0]) == 1
