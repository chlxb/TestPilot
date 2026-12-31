from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from testpilot import bitable
from testpilot.feishu import ProbeError, Rejected


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(bitable, "authenticate", lambda _: "token")
    send = Mock()
    monkeypatch.setattr(bitable, "request", send)
    return bitable.Table(SimpleNamespace(base="base", table="tbl1")), send


def page(key, more=True):
    return {"data": {"items": [{"field_id": key, "field_name": key, "type": 1}],
                     "has_more": more, "page_token": "a+"}}


def test_fields(api):
    table, send = api
    send.side_effect = [page("one"), page("two", False)]
    assert list(table.schema()) == ["one", "two"]
    assert all("/fields?" in c.args[1] and c.kwargs["payload"] is None for c in send.call_args_list)
    assert "a%2B" in send.call_args.args[1]


@pytest.mark.parametrize("last", [page("two"), Rejected("denied")])
def test_partial(api, last):
    table, send = api
    send.side_effect = [page("one"), last]
    with pytest.raises(ProbeError):
        table.schema()
    assert send.call_count == 2


def test_inventory(api, monkeypatch):
    table, send = api
    monkeypatch.setattr("testpilot.feishu.request", send)
    fields = {"库存": 12}
    send.return_value = {"data": {"record": {"record_id": "recABC", "fields": fields}}}
    assert table.create(fields) == "recABC"
    assert send.call_args.kwargs["payload"] == {"fields": fields}
    assert table.read("recABC") == fields
    assert table.update("recABC", {"库存": 3}) == "recABC"
    assert send.call_args.kwargs["method"] == "PUT"
    assert send.call_args.kwargs["payload"] == {"fields": {"库存": 3}}
    with pytest.raises(ProbeError):
        table.update("recXYZ", fields)
    send.side_effect = [page("one"), page("two", False)]
    assert len(table.search("名称", "纸")) == 2
    assert send.call_args.kwargs["payload"]["filter"]["conditions"][0]["value"] == ["纸"]



def test_images(api):
    table, send = api
    files = {"a.png": b"image1", "b.png": b"image2"}
    saved = {}
    send.side_effect = [{"data": {"file_token": "first"}}, Rejected("denied"),
                        {"data": {"file_token": "second"}}]
    persist = Mock()
    with pytest.raises(Rejected):
        table.upload_files(files, saved, persist)
    assert saved == {"a.png": "first"}
    assert table.upload_files(files, saved, persist)[1]["file_token"] == "second"
    assert send.call_count == 3 and persist.call_count == 2
    assert all(c.args[1] == "drive/v1/medias/upload_all" for c in send.call_args_list)

