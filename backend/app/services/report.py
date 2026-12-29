import hashlib
import json
import os
from pathlib import Path
import re
import stat

from app.adapters.engine.execution import fingerprint, report_path_valid, safe_path, verify_report_identity
from app.core.errors import ProjectError
from app.adapters.engine.regression import validate_results, checksum
from app.schemas.task import TaskResponse

FIXED = {"report.html", "results.xml", "explore.json", "after.png"}


class ReportService:
    def __init__(self, repository, engine):
        self.repository = repository
        self.engine = engine

    def list(self, project_id):
        return [TaskResponse(**self.repository.details(row)) for row in self.repository.list(project_id, reports_only=True)]

    def task(self, project_id, task_id):
        task = self.repository.get(project_id, task_id)
        if not task["report_path"]:
            raise ProjectError(404, "report_not_found", "任务尚无报告")
        return task

    def directory(self, task):
        workspace = self.engine.checked_workspace()
        root = Path(workspace.paths["reports"])
        if fingerprint(root) != task["reports_key"]:
            raise ProjectError(503, "report_workspace_changed", "报告工作空间已经改变")
        try:
            if not report_path_valid(task, task["report_path"]):
                raise ValueError
            path = safe_path(root, task["report_path"])
            if not path.is_dir():
                raise FileNotFoundError
            verify_report_identity(task, path, task["report_path"])
            return path
        except (ValueError, OSError):
            raise ProjectError(404, "report_unavailable", "报告目录缺失或不可访问") from None

    @staticmethod
    def artifacts(directory):
        files = []
        candidates = [p.name for p in directory.iterdir()
                      if p.name in FIXED or re.fullmatch(r"page-\d+\.png", p.name)]
        evidence = directory / "evidence"
        if evidence.is_dir() and not evidence.is_symlink() and not evidence.is_junction():
            for root, dirs, names in os.walk(evidence, followlinks=False):
                dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink() and not (Path(root) / d).is_junction()]
                candidates.extend((Path(root) / name).relative_to(directory).as_posix() for name in names
                                  if name.endswith((".png", ".zip")))
        for relative in sorted(candidates):
            try:
                path = safe_path(directory, relative)
                if not stat.S_ISREG(path.stat().st_mode):
                    continue
            except (OSError, ValueError):
                continue
            files.append({"id": hashlib.sha256(relative.encode()).hexdigest(), "name": relative,
                          "kind": "image" if relative.endswith(".png") else "download"})
        return files

    def detail(self, project_id, task_id):
        task = self.task(project_id, task_id)
        result = {"task": TaskResponse(**self.repository.details(task)), "file_status": "available",
                  "artifacts": [], "pages": None, "issue_count": None}
        try:
            directory = self.directory(task)
            artifacts = self.artifacts(directory)
        except (ProjectError, OSError, ValueError):
            result["file_status"] = "unavailable"
            return result
        result["artifacts"] = artifacts
        if task["mode"] == "goal_explore":
            from app.services.goal_report import present
            return present(self.repository, result, directory)
        if task["mode"] == "regression":
            return self.regression(result, directory)
        try:
            path = safe_path(directory, "explore.json")
            if not path.is_file():
                raise ValueError
            raw = json.loads(path.read_text(encoding="utf-8"))
            pages = []
            if not isinstance(raw["pages"], list):
                raise ValueError
            names = {item["name"]: item["id"] for item in artifacts if item["kind"] == "image"}
            for row in raw["pages"]:
                if not isinstance(row, dict) or not isinstance(row.get("issues"), list):
                    raise ValueError
                issues = row["issues"]
                if not all(isinstance(issue, str) for issue in issues):
                    raise ValueError
                image = row.get("image")
                image_id = names.get(image) if isinstance(image, str) else None
                image_missing = isinstance(image, str) and not image_id
                if image_missing:
                    result["file_status"] = "partial"
                pages.append({"path": str(row.get("path", "")), "title": str(row.get("title", "")),
                              "issues": issues, "image_id": image_id, "image_missing": image_missing})
            result["pages"] = pages
            result["issue_count"] = sum(len(row["issues"]) for row in pages)
        except (OSError, ValueError, TypeError, KeyError):
            result["file_status"] = "partial"
        if task["report_completeness"] == "partial" or not {"report.html", "results.xml"}.issubset(
                {item["name"] for item in artifacts}):
            result["file_status"] = "partial"
        return result

    def regression(self, report, directory):
        task = report["task"]
        if task.report_completeness != "complete":
            report["file_status"] = "partial"
        names = {a["name"]:a["id"] for a in report["artifacts"]}
        if not {"report.html","results.xml"}.issubset(names):
            report["file_status"] = "partial"
        try:
            path = safe_path(directory, "regression.json")
            if not path.is_file() or path.stat().st_size > 32_000_000:
                raise ValueError
            data = json.loads(path.read_bytes())
            row = dict(self.repository.get(task.project_id, task.id))
            counts = validate_results(row | {"cases":task.cases}, data)
            if checksum(data) != self.repository.proof(task.id) or counts != task.counts:
                raise ValueError
            for item in data["items"]:
                paths = item.pop("evidence", [])
                item["images"] = [names[path] for path in paths if path in names]
                item["missing"] = len(paths) != len(item["images"])
                if item["missing"]:
                    report["file_status"] = "partial"
            report["results"] = data["items"]
            report["executed"] = counts["passed"] + counts["failed"]
            if report["executed"] and task.report_completeness == "complete":
                report["pass_rate"] = round(100 * counts["passed"] / len(task.cases), 2)
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            report["file_status"] = "partial"
            report["results"] = None
        return report

    def artifact(self, project_id, task_id, artifact_id):
        task = self.task(project_id, task_id)
        if task["mode"] == "goal_explore":
            raise ProjectError(404,"artifact_not_found","请通过场景查看已核验证据")
        directory = self.directory(task)
        for item in self.artifacts(directory):
            if item["id"] == artifact_id:
                return safe_path(directory, item["name"]), item
        raise ProjectError(404, "artifact_not_found", "报告产物不存在")
