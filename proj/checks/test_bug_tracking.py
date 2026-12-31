import json
from types import SimpleNamespace
import pytest

from testpilot.bug_draft import draft
from testpilot.feishu import ProbeError


@pytest.fixture
def sample(tmp_path):
    folder = tmp_path / "demo/explore/run"
    folder.mkdir(parents=True)
    (folder / "explore.json").write_text(json.dumps([
        dict(steps="a", outcome="mismatch"), dict(steps="b", outcome="blocked")]))
    (folder / "a.png").write_bytes(b"\x89PNG\r\n\x1a\nimage")
    data = dict(report="explore/run", source="explore.json", case="a", title="issue",
                expected="ok", actual="error", steps=["open"], evidence=["a.png"],
                basis="rule", category="business")
    return SimpleNamespace(reports=tmp_path, local=tmp_path), folder, data


def test_review(sample):
    ws, _, data = sample
    assert not draft(ws, "demo", data)["missing"]
    for change in [dict(case="b"), dict(category="environment"), dict(basis=""), dict(evidence=[])]:
        assert draft(ws, "demo", dict(data, **change))["status"] == "待核实"


@pytest.fixture
def tracker(sample):
    from unittest.mock import Mock
    from testpilot.bug_tracking import Tracker
    from testpilot.table_mapping import approval
    ws, folder, data = sample
    table = Mock(base="base", target=SimpleNamespace(table="tbl", app_id="app"))
    table.schema.return_value = {"a": dict(name="title", type=1), "b": dict(name="images", type=17)}
    mapping = dict(fields=[dict(id="a", type=1, source="title"),
                           dict(id="b", type=17, source="attachments", optional=True)])
    service = Tracker(ws, "demo", "pid", "default", mapping, table)
    mapping.update(service.target)
    args = ws.local, "default", mapping, table.schema()
    approval(*args, approval(*args)["signature"])
    table.create.return_value = "recA"
    table.read.return_value = {"title": "issue"}
    return service


def test_preview(tracker, sample):
    import os
    _, folder, data = sample
    data["attachments"] = ["a.png"]
    assert tracker.preview(data)["attachments"] == ["a.png"]
    before = tracker.plan(data)[0]
    (folder / "a.png").write_bytes(b"\x89PNG\r\n\x1a\nother")
    assert before != tracker.plan(data)[0]
    with pytest.raises(ProbeError):
        tracker.preview(dict(data, attachments=["../a.png"]))
    os.link(folder / "a.png", folder / "copy.png")
    with pytest.raises(ProbeError):
        tracker.preview(data)
    tracker.table.create.assert_not_called()
    tracker.table.upload_files.assert_not_called()



def test_once(tracker, sample):
    from concurrent.futures import ThreadPoolExecutor
    from testpilot.bug_tracking import Tracker
    keys = [tracker.preview(sample[2])["preview"] for _ in range(2)]
    def send(key):
        try:
            return tracker.submit(key)["status"]
        except ProbeError:
            return "occupied"
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(send, keys)) == ["occupied", "verified"]
    restarted = Tracker(tracker.ws, "demo", "pid", "default", tracker.mapping, tracker.table)
    with pytest.raises(ProbeError):
        restarted.submit(keys[0])
    tracker.table.create.assert_called_once()


@pytest.mark.parametrize("upload", [True, False])
def test_uncertain(tracker, sample, upload):
    data = sample[2]
    if upload:
        data["attachments"] = ["a.png"]
        tracker.table.upload_files.side_effect = ProbeError("timeout")
    tracker.table.create.side_effect = ProbeError("timeout")
    for _ in range(2):
        key = tracker.preview(data)["preview"]
        with pytest.raises(ProbeError):
            tracker.submit(key)
    assert tracker.table.create.call_count == int(not upload)


def test_readback(tracker, sample):
    tracker.table.read.side_effect = [ProbeError("timeout"), {"title": "different"}, {"title": [{"text": "issue"}]}]
    key = tracker.preview(sample[2])["preview"]
    assert tracker.submit(key)["status"] == "pending"
    assert tracker.show("recA")[0]["status"] == "pending"
    assert tracker.show("explore/run")[0]["status"] == "verified"
    tracker.table.create.assert_called_once()



def test_rejected(tracker, sample):
    from testpilot.feishu import Rejected
    tracker.table.create.side_effect = [Rejected("refused"), "recA"]
    key = tracker.preview(sample[2])["preview"]
    with pytest.raises(Rejected):
        tracker.submit(key)
    with pytest.raises(ProbeError):
        tracker.submit(key, True)
    new = tracker.preview(sample[2])["preview"]
    assert tracker.submit(new, True)["status"] == "verified"



def test_link(tracker, sample):
    import shutil
    _, folder, data = sample
    tracker.table.search.return_value = [{"record_id": "recA"}, {"record_id": "recB"}]
    assert tracker.candidates(data)["records"] == ["recA", "recB"]
    tracker.table.search.side_effect = ProbeError("denied")
    assert not tracker.candidates(data)["checked"]
    shutil.copytree(folder, folder.parent / "second")
    for report in ("explore/run", "explore/second"):
        key = tracker.preview(dict(data, report=report))["preview"]
        tracker.link(key, "recA")
    assert len(tracker.show("recA")) == 2
    tracker.table.create.assert_not_called()



@pytest.fixture
def retest(tracker, sample):
    from testpilot.table_mapping import approval
    ws, folder, data = sample
    tracker.mapping["fields"].append(dict(id="s", type=3, source="status", optional=True,
                                         options=dict(ready="R", passed="P", failed="F")))
    tracker.table.schema.return_value["s"] = dict(name="state", type=3, options=[dict(name=x) for x in "RPF"])
    args = ws.local, "default", tracker.mapping, tracker.table.schema()
    approval(*args, approval(*args)["signature"])
    tracker.table.read.return_value = {"state": "R"}
    origin = tracker.link(tracker.preview(data)["preview"], "recA")["finding"]
    second = folder.parent.parent / "regression/r"
    second.mkdir(parents=True)
    (second / "e.txt").write_text("observed")
    (second / "regression.json").write_text(json.dumps({"items": [
        dict(case_id=x, outcome=x) for x in ["passed", "failed", "blocked", "skipped"]]}))
    return dict(report="regression/r", source="regression.json", case="passed", origin=origin,
                evidence=["e.txt"], category="business")


def test_retest(tracker, retest):
    assert tracker.retest("recA", retest)["proposed"] == "P"
    assert tracker.retest("recA", dict(retest, case="failed"))["proposed"] == "F"
    for case in ["blocked", "skipped"]:
        with pytest.raises(ProbeError):
            tracker.retest("recA", dict(retest, case=case))
    tracker.table.read.return_value = {"state": "?"}
    with pytest.raises(ProbeError):
        tracker.retest("recA", retest)
    tracker.table.update.assert_not_called()



@pytest.mark.parametrize("mode", ["conflict", "timeout", "success"])
def test_update(tracker, retest, mode):
    key = tracker.retest("recA", retest)["preview"]
    if mode == "conflict":
        tracker.table.read.return_value = {"state": "F"}
    elif mode == "timeout":
        tracker.table.update.side_effect = ProbeError("timeout")
    if mode == "success":
        tracker.table.read.side_effect = [{"state": "R"}, {"state": "R"}, {"state": "P"}]
        assert tracker.confirm_retest(key)["status"] == "verified"
        tracker.table.update.assert_called_once_with("recA", {"state": "P"})
        tracker.table.read.side_effect = None
    else:
        with pytest.raises(ProbeError):
            tracker.confirm_retest(key)
    with pytest.raises(ProbeError):
        tracker.confirm_retest(key)
    assert tracker.table.update.call_count == int(mode != "conflict")



def test_wrong_project(tracker, sample):
    with pytest.raises(ProbeError, match="项目"):
        tracker.preview(dict(sample[2], project_id="other"))
    tracker.table.create.assert_not_called()
