from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.schemas.task import TaskResponse


def report_router(service):
    router = APIRouter(prefix="/projects/{project_id}/test-reports", tags=["test-reports"])

    @router.get("", response_model=list[TaskResponse])
    def list_reports(project_id: str):
        return service.list(project_id)

    @router.get("/{task_id}")
    def report_detail(project_id: str, task_id: str):
        return service.detail(project_id, task_id)

    @router.get("/{task_id}/artifacts/{artifact_id}")
    def report_artifact(project_id: str, task_id: str, artifact_id: str):
        path, item = service.artifact(project_id, task_id, artifact_id)
        if item["kind"] == "image":
            return FileResponse(path, media_type="image/png", headers={"X-Content-Type-Options": "nosniff"})
        types = {".html": "text/html", ".xml": "application/xml", ".json": "application/json", ".zip": "application/zip"}
        return FileResponse(path, media_type=types.get(path.suffix, "application/octet-stream"),
                            filename=path.name, headers={"X-Content-Type-Options": "nosniff",
                                                        "Content-Security-Policy": "sandbox; default-src 'none'"})

    return router
