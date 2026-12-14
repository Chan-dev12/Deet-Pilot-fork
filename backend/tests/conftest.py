"""Shared pytest fixtures. Unit tests need none of this; integration/e2e tests use ``api``."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

# Never talk to a real LLM or the network in tests (AGENTS.md §10).
os.environ.setdefault("DSP_LLM_MODEL", "")
os.environ["DSP_JOBS_INLINE"] = "true"
# API tests must not depend on whether `npm run build` was run (tests/integration/test_spa.py
# switches it on with its own build folder).
os.environ["DSP_SERVE_FRONTEND"] = "false"

REPO = Path(__file__).resolve().parents[2]
DATASETS = REPO / "datasets" / "synthetic" / "v1"
PASSWORD = "test-password-123"


def _reset_caches() -> None:
    from app import db, domain
    from app.settings import get_settings

    get_settings.cache_clear()
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()
    domain._yaml.cache_clear()


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DSP_DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setenv("DSP_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("DSP_JOBS_INLINE", "true")
    monkeypatch.setenv("DSP_LLM_MODEL", "")
    _reset_caches()
    from app.cli import _alembic_upgrade, seed_rules

    _alembic_upgrade()
    seed_rules()
    yield tmp_path
    from app.db import get_engine

    get_engine().dispose()
    _reset_caches()


class Api:
    """TestClient wrapper: one client per user, plus audit-coverage assertion for mutations."""

    def __init__(self) -> None:
        from fastapi.testclient import TestClient

        from app.main import create_app

        self._app = create_app()
        self._clients: dict[str, TestClient] = {}
        self._tc = TestClient

    def user(self, username: str, role: str) -> None:
        from app.cli import main as cli

        cli(["create-user", "--username", username, "--role", role, "--password", PASSWORD])
        client = self._tc(self._app)
        r = client.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
        assert r.status_code == 200, r.text
        self._clients[username] = client

    def audit_count(self) -> int:
        from sqlalchemy import func, select

        from app.db import get_sessionmaker
        from app.models import AuditLog

        with get_sessionmaker()() as db:
            return db.scalar(select(func.count()).select_from(AuditLog)) or 0

    def call(self, who: str, method: str, path: str, expect: int | None = 200, **kw):
        before = self.audit_count()
        r = self._clients[who].request(method, "/api/v1" + path, **kw)
        if expect is not None:
            assert r.status_code == expect, f"{method} {path}: {r.status_code} {r.text}"
        if method != "GET" and r.status_code < 300 and not path.startswith("/auth/"):
            assert self.audit_count() > before, f"{method} {path} wrote no audit row"
        return r

    def get(self, who, path, **kw):
        return self.call(who, "GET", path, **kw).json()

    def post(self, who, path, expect=200, **kw):
        return self.call(who, "POST", path, expect=expect, **kw)


@pytest.fixture()
def api(app_env) -> Api:
    a = Api()
    a.user("eng1", "engineer")
    a.user("appr1", "approver")
    a.user("view1", "viewer")
    return a
