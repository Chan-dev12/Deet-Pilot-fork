"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI

from app import errors
from app.api.v1 import core, documents, mds, vendors


def create_app() -> FastAPI:
    app = FastAPI(
        title="DataSheet Pilot API",
        version="0.1.0-mvp",
        description="PDS → MDS → vendor compliance → TBE for centrifugal pumps (MVP).",
    )
    errors.install(app)
    for module in (core, documents, mds, vendors):
        app.include_router(module.router, prefix="/api/v1")

    @app.get("/api/health", include_in_schema=False)
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
