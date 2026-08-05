"""The HTTP surface the web app talks to.

Thin by design. Every route resolves the same config the CLI resolves, calls the
same pipeline function the CLI calls, and returns the same Pydantic models the
pipeline produces. There is no logic here that the CLI does not also go through,
which is what keeps the two from drifting.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from lps.api.deps import close_stores
from lps.api.routers import documents, ingest, pipeline, runs, settings, templates
from lps.observability import setup_logging
from lps.settings import setting

# The dev server's origin. Same-origin in production, where Next.js proxies /api.
DEV_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging(logging.INFO)
    yield
    close_stores()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Legal Pattern System",
        description=(
            "Learn a firm's filing patterns from past documents, draft new ones, and "
            "record what a lawyer changes."
        ),
        version=str(setting("agents.prompt_version")),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=DEV_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for router in (settings.router, templates.router, ingest.router, pipeline.router, documents.router, runs.router):
        app.include_router(router, prefix="/api")

    @app.get("/api/health", tags=["settings"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
