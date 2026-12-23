import hashlib

from app.adapters.engine.workspace import EngineAdapter
from app.core.errors import ProjectError
from app.repositories.project import ProjectRepository
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate


class ProjectService:
    def __init__(self, repository: ProjectRepository, engine: EngineAdapter):
        self.repository = repository
        self.engine = engine

    @staticmethod
    def response(row) -> ProjectResponse:
        return ProjectResponse(**dict(row), asset_path=row["code"])

    def list(self, query: str) -> list[ProjectResponse]:
        return [self.response(row) for row in self.repository.list(query.strip())]

    def get(self, project_id: str) -> ProjectResponse:
        row = self.repository.get(project_id)
        if row is None:
            raise ProjectError(404, "project_not_found", "项目不存在")
        return self.response(row)

    def create(self, data: ProjectCreate) -> ProjectResponse:
        existing = self.repository.find_code(data.code)
        if existing is not None and existing["state"] == "ready":
            raise ProjectError(409, "project_exists", "项目标识已存在", "code")
        if existing is not None and (existing["name"], existing["description"]) != (data.name, data.description):
            raise ProjectError(409, "project_pending", "项目创建未完成，请使用原项目名称和描述重试", "code")
        workspace = self.engine.workspace()
        root_key = hashlib.sha256(workspace.projects.encode("utf-8")).hexdigest()
        row = self.repository.reserve(data, root_key)
        self.engine.init_project(workspace, data.code, row["id"])
        return self.response(self.repository.complete(row["id"]))

    def update(self, project_id: str, data: ProjectUpdate) -> ProjectResponse:
        return self.response(self.repository.update(project_id, data))
