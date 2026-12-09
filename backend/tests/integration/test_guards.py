"""Audit append-only guard, auth, roles, problem+json."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.audit import ImmutableError


def test_audit_rows_are_append_only(api):
    from app.db import get_sessionmaker
    from app.models import AuditLog

    with get_sessionmaker()() as db:
        row = db.scalar(select(AuditLog).limit(1))
        row.action = "tampered"
        with pytest.raises(ImmutableError):
            db.flush()
        db.rollback()
        row = db.scalar(select(AuditLog).limit(1))
        db.delete(row)
        with pytest.raises(ImmutableError):
            db.flush()


def test_login_required_and_problem_json(app_env):
    from fastapi.testclient import TestClient

    from app.main import create_app

    c = TestClient(create_app())
    r = c.get("/api/v1/projects")
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
    r = c.post("/api/v1/auth/login", json={"username": "nobody", "password": "x"})
    assert r.status_code == 401


def test_roles(api):
    api.post("view1", "/projects", expect=403, json={"code": "V1", "name": "x"})
    p = api.post("eng1", "/projects", expect=201, json={"code": "V1", "name": "x"}).json()
    api.post("eng1", "/projects", expect=409, json={"code": "V1", "name": "x"})
    api.post("eng1", "/projects", expect=422, json={"code": "V2", "name": "x", "extra": 1})
    assert api.get("view1", f"/projects/{p['id']}")["code"] == "V1"
    me = api.get("appr1", "/auth/me")
    assert me["role"] == "approver"
    st = api.get("view1", "/system/status")
    assert st["llm"]["mode"] == "no_ai" and st["llm"]["label"] == "Pattern check (no AI)"
