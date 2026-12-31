import hashlib
import json
from types import SimpleNamespace

import pytest

from testpilot.integrations.feishu.table_mapping import approval, check, select, ProbeError
from testpilot.project_adapters.feishu_config import settings


def test_project_mapping(tmp_path, monkeypatch):
    monkeypatch.setattr("os.environ", {"TP_FEISHU_APP_ID": "cli_test", "TP_FEISHU_APP_SECRET": "dummy"})
    with pytest.raises(ProbeError, match="ALPHA_APP_ID"):
        settings(SimpleNamespace(engine_root=tmp_path), "alpha")
    for project, member in [("alpha", "sampleA"), ("beta", "sampleB")]:
        folder = tmp_path / project / "integrations/feishu"
        folder.mkdir(parents=True)
        target = dict(project_id=project, table="tbl" + project, base_digest="fixture")
        data = dict(target, version=1, purpose="bug", fields=[
            dict(id=project, type=3, source="owner", options={"tester": member})])
        (folder / "default.json").write_text(json.dumps(data), encoding="utf8")
        alias, mapping = select(tmp_path / project, None, project)
        bound = check(mapping, target, {project: dict(name=project, type=3, options=[dict(name=member)])})
        expected = hashlib.sha256(json.dumps([alias, data, bound], sort_keys=True).encode()).hexdigest()
        assert approval(tmp_path, alias, mapping, bound)["signature"] == expected
        with pytest.raises(ProbeError):
            select(tmp_path / project, alias, "other")
