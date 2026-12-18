import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.core.errors import register_error_handlers
from api.integrations.storage import ensure_bucket
from api.jobs.recovery import recover_unfinished_jobs
from api.routers import (
    account,
    auth,
    canvas,
    chat,
    courses,
    dashboard,
    files,
    flashcards,
    materials,
    quizzes,
    summaries,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    ensure_bucket()
    recovery = asyncio.create_task(recover_unfinished_jobs())
    yield
    recovery.cancel()


def create_app() -> FastAPI:
    application = FastAPI(
        title="StudyCompanion API",
        version="0.1.0",
        lifespan=lifespan,
    )
    register_error_handlers(application)
    application.include_router(auth.router)
    application.include_router(canvas.router)
    application.include_router(courses.router)
    application.include_router(materials.router)
    application.include_router(files.router)
    application.include_router(chat.router)
    application.include_router(quizzes.router)
    application.include_router(flashcards.router)
    application.include_router(summaries.router)
    application.include_router(dashboard.router)
    application.include_router(account.router)

    @application.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
