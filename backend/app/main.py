import uvicorn
from fastapi import FastAPI

from app.api.health import router
from app.core.config import load_settings


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(title="TestPilot", debug=settings.app_debug)
    app.include_router(router, prefix=settings.api_prefix)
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
