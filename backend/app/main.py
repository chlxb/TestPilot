import sqlite3

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.adapters.engine.workspace import EngineAdapter
from app.api.health import router
from app.api.projects import project_router
from app.core.errors import ProjectError
from app.repositories.project import ProjectRepository
from app.services.project import ProjectService
from app.core.config import load_settings


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(title="TestPilot", debug=settings.app_debug)
    app.include_router(router, prefix=settings.api_prefix)
    service = ProjectService(ProjectRepository(settings.database_path), EngineAdapter(settings.engine_root))
    app.include_router(project_router(service), prefix=settings.api_prefix)

    @app.exception_handler(ProjectError)
    async def project_error(request: Request, error: ProjectError):
        return JSONResponse(status_code=error.status, content={"detail": error.detail})

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    async def database_error(request: Request, error: Exception):
        return JSONResponse(status_code=503, content={"detail": {
            "code": "database_unavailable", "message": "项目数据库暂时不可用，请检查配置和权限后重试"
        }})

    return app


if __name__ == "__main__":
    try:
        config = load_settings()
    except ValueError as error:
        raise SystemExit(str(error)) from None

    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=config.server_host,
        port=config.server_port,
        reload=config.server_reload,
        log_level=config.log_level.lower(),
    )
