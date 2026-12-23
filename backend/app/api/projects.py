from fastapi import APIRouter

from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from app.services.project import ProjectService


def project_router(service: ProjectService) -> APIRouter:
    router = APIRouter(prefix="/projects", tags=["projects"])

    @router.get("", response_model=list[ProjectResponse])
    def list_projects(q: str = ""):
        return service.list(q)

    @router.get("/{project_id}", response_model=ProjectResponse)
    def get_project(project_id: str):
        return service.get(project_id)

    @router.post("", status_code=201, response_model=ProjectResponse)
    def create_project(data: ProjectCreate):
        return service.create(data)

    @router.patch("/{project_id}", response_model=ProjectResponse)
    def update_project(project_id: str, data: ProjectUpdate):
        return service.update(project_id, data)

    return router
