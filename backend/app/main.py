"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI

from app import errors
from app.api.v1 import core, documents, mds, vendors
from app.settings import get_settings
from app.spa import mount_spa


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

    # Last, so every API route above wins over the catch-all page route.
    if get_settings().serve_frontend:
        mount_spa(app, get_settings().frontend_dist)

    return app


app = create_app()
