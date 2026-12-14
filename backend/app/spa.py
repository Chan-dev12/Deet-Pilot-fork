"""Serve the built frontend (``frontend/dist``) from the API process: one port for the prototype.

Optional: when the build folder does not exist (backend-only development, tests), nothing is
mounted and the frontend is served by ``npm run dev`` as before. Only files inside the build folder
are ever served; ``/api/...`` paths are never answered with the app page. Uploaded documents are
not here: they stay behind the authenticated document endpoints (AGENTS.md §7).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

# Paths the SPA must never shadow: an unknown API or docs path stays a real 404.
_RESERVED_PREFIXES = ("api/", "docs", "redoc", "openapi.json")


def _safe_file(root: Path, rel: str) -> Path | None:
    """The file ``rel`` inside ``root``, or None (missing, a folder, or outside ``root``)."""
    try:
        candidate = (root / rel).resolve()
    except (OSError, ValueError):
        return None
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def mount_spa(app: FastAPI, dist: Path) -> bool:
    """Serve ``dist`` (a Vite build) at ``/``. False, and nothing mounted, if there is no build."""
    root = dist.resolve()
    index = root / "index.html"
    if not index.is_file():
        return False

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path == "api" or path.startswith(_RESERVED_PREFIXES):
            raise HTTPException(status_code=404)
        found = _safe_file(root, path) if path else None
        if found is not None:
            # Hashed build assets never change; index.html must always be re-checked.
            immutable = path.startswith("assets/")
            cache = "public, max-age=31536000, immutable" if immutable else "no-cache"
            return FileResponse(found, headers={"Cache-Control": cache})
        if path.startswith("assets/"):
            raise HTTPException(status_code=404)
        # Client-side route (e.g. /tbe?project=...): the app page handles it.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return True
