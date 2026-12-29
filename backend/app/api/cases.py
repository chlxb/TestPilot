from fastapi import APIRouter, Query

from app.schemas.case import ReviewCommand, BindingCommand


def case_router(service):
    router = APIRouter(prefix="/projects/{project_id}/test-cases", tags=["test-cases"])

    @router.get("")
    def list_cases(project_id: str, q: str = Query("", max_length=200), module: str | None = None,
                   types: list[str] = Query(default=[]), state: str | None = None):
        return service.list(project_id, q, module, types, state)

    @router.get("/{candidate_id}")
    def detail(project_id: str, candidate_id: str):
        return service.detail(project_id, candidate_id)

    @router.post("/{candidate_id}/reviews")
    def review(project_id: str, candidate_id: str, data: ReviewCommand):
        return service.repo.review(project_id, candidate_id, data)

    @router.put("/{candidate_id}/binding")
    def bind(project_id: str, candidate_id: str, data: BindingCommand):
        return service.bind(project_id, candidate_id, data)

    return router
