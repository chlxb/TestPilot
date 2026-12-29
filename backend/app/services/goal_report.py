import json
from app.adapters.engine.execution import evidence_file
from app.repositories.goal import proof

OUTCOMES = ("matched", "mismatch", "pending", "blocked", "uncovered")


def present(repo, report, directory):
    task = report["task"]
    snapshot = task.goal
    index = proof(repo,task.id)
    verified = {}
    report["artifacts"] = []
    report["goal"] = {"steps":[], "scenarios":[], "verified":False, "all_matched":False}
    info = report["goal"]
    if index.get("snapshot") != snapshot["version"]:
        report["file_status"]="unavailable"
        return report
    partial = task.report_completeness != "complete"
    for k,digest in index["evidence"].items():
        try:
            seq = int(k)
            if seq<0 or str(seq)!=k:
                raise ValueError
            item = evidence_file(directory,f"step-{seq}.json",digest)
            if item["seq"] != seq:
                raise ValueError
            verified[seq] = item
            info["steps"].append(item)
        except (ValueError,KeyError,TypeError,OSError):
            partial = True
    scenarios = snapshot["plan"]
    if not partial:
        try:
            data = evidence_file(directory,"goal.json",index["digest"])
            if data["task"]!=task.id or data["snapshot"]!=snapshot["version"] or data["counts"]!=task.counts:
                raise ValueError
            scenarios = data["scenarios"]
        except (TypeError,ValueError,KeyError,OSError):
            partial = True
    for scenario in scenarios:
        refs = scenario.get("evidence",[])
        info["scenarios"].append({**scenario, "missing":[n for n in refs if n not in verified]})
    targets = snapshot["objective"].splitlines()
    covered = {s["target"] for s in scenarios}
    for index,line in enumerate(targets):
        if line.strip() and index not in covered:
            info["scenarios"].append({"target":index,"title":line,"outcome":"uncovered","reason":"缺少已核验场景"})
    info["counts"] = {k:sum((s.get("outcome") or "uncovered")==k for s in info["scenarios"]) for k in OUTCOMES}
    info["verified"] = not partial
    info["all_matched"] = (not partial and len(scenarios)>0 and info["counts"]["matched"]==len(info["scenarios"])
                           and all(s.get("evidence") and all(n in verified for n in s["evidence"]) for s in scenarios))
    if partial:
        report["file_status"]="partial"
    return report
