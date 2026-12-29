import sqlite3
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler

from app.adapters.engine.workspace import EngineAdapter
from app.api.health import router
from app.api.requirements import requirement_router
from app.services.materials import Materials
from app.api.projects import project_router
from app.api.tasks import task_router
from app.api.reports import report_router
from app.api.cases import case_router
from app.services.case import CaseService
from app.services.report import ReportService
from app.repositories.task import TaskRepository
from app.services.task_worker import TaskWorker
from app.api.configurations import configuration_router
from app.repositories.configuration import ConfigurationRepository
from app.services.configuration import ConfigurationService
from app.core.errors import ProjectError
from app.repositories.project import ProjectRepository
from app.services.project import ProjectService
from app.core.config import load_settings


def create_app() -> FastAPI:
    settings = load_settings()
    engine = EngineAdapter(settings.engine_root)
    tasks = TaskRepository(settings.database_path)
    tasks.engine = engine
    worker = TaskWorker(tasks, engine, settings.task_timeout_seconds)

    @asynccontextmanager
    async def lifespan(app):
        worker.startup()
        try:
            yield
        finally:
            worker.stop()

    app = FastAPI(title="TestPilot", debug=settings.app_debug, lifespan=lifespan)
    app.include_router(router, prefix=settings.api_prefix)
    app.include_router(task_router(tasks, worker), prefix=settings.api_prefix)
    app.include_router(report_router(ReportService(tasks, engine)), prefix=settings.api_prefix)
    projects = ProjectRepository(settings.database_path)
    app.include_router(case_router(CaseService(projects, tasks, engine)), prefix=settings.api_prefix)
    app.include_router(requirement_router(Materials(projects, engine, settings)), prefix=settings.api_prefix)
    service = ProjectService(projects, engine)
    app.include_router(project_router(service), prefix=settings.api_prefix)

    app.include_router(configuration_router(ConfigurationService(ConfigurationRepository(settings.database_path), engine)),
                       prefix=settings.api_prefix)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        if any(part in request.url.path for part in ("/test-configurations", "/test-tasks", "/requirement")):
            return JSONResponse(status_code=422, content={"detail": [
                {key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()
            ]})
        return await request_validation_exception_handler(request, error)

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
