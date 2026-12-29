from fastapi import APIRouter

from app.schemas.configuration import (
    AuthStatusResponse, ConfigurationCreate, ConfigurationResponse, ConfigurationUpdate,
)
from app.services.configuration import ConfigurationService


def configuration_router(service: ConfigurationService) -> APIRouter:
    router = APIRouter(prefix="/projects/{project_id}/test-configurations", tags=["test-configurations"])

    @router.get("", response_model=list[ConfigurationResponse])
    def list_configurations(project_id: str):
        return service.list(project_id)

    @router.post("", status_code=201, response_model=ConfigurationResponse)
    def create_configuration(project_id: str, data: ConfigurationCreate):
        return service.create(project_id, data)

    @router.get("/{configuration_id}", response_model=ConfigurationResponse)
    def get_configuration(project_id: str, configuration_id: str):
        return service.get(project_id, configuration_id)

    @router.patch("/{configuration_id}", response_model=ConfigurationResponse)
    def update_configuration(project_id: str, configuration_id: str, data: ConfigurationUpdate):
        return service.update(project_id, configuration_id, data)

    @router.get("/{configuration_id}/auth-status", response_model=AuthStatusResponse)
    def auth_status(project_id: str, configuration_id: str):
        return service.auth_status(project_id, configuration_id)

    return router
