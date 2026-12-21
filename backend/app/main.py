import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from backend.app.api.analyses import AnalysisStore, analysis_router
from backend.app.api.evaluations import evaluation_router
from backend.app.api.health import router as health_router
from backend.app.core.config import Settings
from backend.app.qa.runner import run_payment_tests
from backend.app.qa.vercel_runner import VercelRunner
from backend.app.schemas.service import AppMetadata
from backend.app.workflow.model import GeminiClient, ModelClient

logger = logging.getLogger("uvicorn.error.testpilot")


def create_app(
    settings: Settings | None = None,
    *,
    model: ModelClient | None = None,
    reports_dir: Path | None = None,
) -> FastAPI:
    config = settings if settings is not None else Settings()
    reports_dir = reports_dir if reports_dir is not None else config.reports_dir
    metadata = AppMetadata(name=config.app_name, version="0.1.0", environment=config.environment)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info("Starting %s %s (%s)", metadata.name, metadata.version, metadata.environment)
        yield
        logger.info("Stopping %s", metadata.name)

    app = FastAPI(title=metadata.name, version=metadata.version, lifespan=lifespan)

    @app.get("/")
    async def root() -> AppMetadata:
        return metadata

    app.include_router(health_router)
    app.include_router(
        analysis_router(
            model if model is not None else GeminiClient(config),
            AnalysisStore(reports_dir),
            VercelRunner(config.runner_snapshot_id)
            if config.runner == "vercel"
            else run_payment_tests,
            access_code=None if config.allow_public_analyses else config.access_code,
            require_access_code=config.runner == "vercel" and not config.allow_public_analyses,
        )
    )
    app.include_router(evaluation_router(reports_dir.parent / "evaluation"))
    return app
