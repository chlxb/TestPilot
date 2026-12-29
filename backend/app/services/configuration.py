from app.adapters.engine.workspace import EngineAdapter
from app.core.errors import ProjectError
from app.repositories.configuration import ConfigurationRepository
from app.schemas.configuration import (
    AuthStatusResponse, ConfigurationCreate, ConfigurationResponse, ConfigurationUpdate,
)


class ConfigurationService:
    def __init__(self, repository: ConfigurationRepository, engine: EngineAdapter):
        self.repository = repository
        self.engine = engine

    def list(self, project_id):
        return [ConfigurationResponse(**dict(row)) for row in self.repository.list(project_id)]

    def get(self, project_id, configuration_id):
        return ConfigurationResponse(**dict(self.repository.get(project_id, configuration_id)))

    def create(self, project_id, data: ConfigurationCreate):
        return ConfigurationResponse(**dict(self.repository.create(project_id, data)))

    def update(self, project_id, configuration_id, data: ConfigurationUpdate):
        return ConfigurationResponse(**dict(self.repository.update(project_id, configuration_id, data)))

    def auth_status(self, project_id, configuration_id):
        with self.repository.connection() as connection:
            config = self.repository.configuration(connection, project_id, configuration_id)
            project = self.repository.project(connection, project_id)
        if config["auth_mode"] == "anonymous":
            return AuthStatusResponse(configuration_id=configuration_id, auth_mode="anonymous",
                                      auth_state="anonymous", asset_path=None)
        path = f'{project["code"]}/{configuration_id}/state.json'
        try:
            status = self.engine.auth_status(project["code"], configuration_id)
        except ProjectError:
            status = "unavailable"
        return AuthStatusResponse(configuration_id=configuration_id, auth_mode="storage_state",
                                  auth_state=status, asset_path=path)
