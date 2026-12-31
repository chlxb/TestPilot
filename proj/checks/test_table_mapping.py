import json

import pytest

from testpilot.table_mapping import ProbeError, check, select

TARGET = dict(project_id="p", table="tblA", base_digest="abc")
CONFIG = dict(**TARGET, version=1, purpose="bug", fields=[dict(id="a", type=1, source="title")])
SCHEMA = {"a": dict(name="标题", type=1)}


def test_scope(tmp_path):
    folder = tmp_path / "integrations/feishu"
    folder.mkdir(parents=True)
    for name in ["a", "b"]:
        (folder / (name + ".json")).write_text(json.dumps(CONFIG))
    assert select(tmp_path, "b", "p")[0] == "b"
    with pytest.raises(ProbeError):
        select(tmp_path, None, "p")
    with pytest.raises(ProbeError):
        select(tmp_path, "a", "other")
    with pytest.raises(ProbeError):
        check(CONFIG, dict(TARGET, table="tblB"), SCHEMA)


def test_review(tmp_path):
    from testpilot.table_mapping import approval
    result = approval(tmp_path, "a", CONFIG, SCHEMA)
    assert not result["enabled"]
    with pytest.raises(ProbeError):
        approval(tmp_path, "a", CONFIG, SCHEMA, require=True)
    assert approval(tmp_path, "a", CONFIG, SCHEMA, result["signature"])["enabled"]
    with pytest.raises(ProbeError):
        approval(tmp_path, "a", dict(CONFIG, version=2), SCHEMA, require=True)



def test_convert():
    from testpilot.table_mapping import convert, reverse
    data = dict(title="x", steps=["y"], tags=["a"], attachments=[dict(file_token="ref")])
    assert convert(CONFIG, SCHEMA, data) == {"标题": "x"}
    schema = dict(SCHEMA, b=dict(name="标签", type=4, options=[dict(name="甲")]), c=dict(name="文件", type=17))
    tags = dict(id="b", type=4, source="tags", options={"a": "甲"})
    mapping = dict(CONFIG, fields=[dict(id="a", type=1, template="{title} {steps}"), tags,
                                  dict(id="c", type=17, source="attachments")])
    bound = check(mapping, TARGET, schema)
    assert convert(mapping, bound, data) == {"标题": "x 1. y", "标签": ["甲"], "文件": data["attachments"]}
    assert reverse(tags, "甲") == "a" and reverse(tags, "?") is None
    with pytest.raises(ProbeError):
        convert(mapping, bound, dict(data, tags=["other"]))
    with pytest.raises(ProbeError):
        convert(mapping, bound, {})
    with pytest.raises(ProbeError):
        check(dict(CONFIG, fields=[tags, tags]), TARGET, schema)



def test_drift(tmp_path):
    from testpilot.table_mapping import reviewed, approval
    field = dict(name="等级", type=3, options=[dict(name="甲", id="1")])
    schema = {"b": field}
    config = dict(CONFIG, fields=[dict(id="b", type=3, source="rank", options={"major": "甲"})])
    signature = approval(tmp_path, "a", config, schema)["signature"]
    approval(tmp_path, "a", config, schema, signature)
    assert reviewed(tmp_path, "a", config, TARGET, dict(schema, **SCHEMA)) == schema
    for bad in [{"c": field}, {"b": dict(field, type=1)}, {"b": dict(field, options=[])},
                {"b": dict(field, options=[dict(name="甲", id="2")])}]:
        with pytest.raises(ProbeError):
            reviewed(tmp_path, "a", config, TARGET, bad)

