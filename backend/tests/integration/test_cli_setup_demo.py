"""`python -m app.cli setup-demo`: one step to a demo-ready database, safe to re-run."""

from __future__ import annotations

import pytest
from sqlalchemy import select


def _state():
    from app.db import get_sessionmaker
    from app.models import AuditLog, Equipment, Project, User

    with get_sessionmaker()() as db:
        users = {u.username: u.role for u in db.scalars(select(User))}
        projects = [p.code for p in db.scalars(select(Project))]
        tags = [e.tag for e in db.scalars(select(Equipment))]
        creates = [a.action for a in db.scalars(select(AuditLog)) if a.action == "user.create"]
        hashes = {u.username: u.password_hash for u in db.scalars(select(User))}
    return users, projects, tags, creates, hashes


def test_setup_demo_creates_users_and_empty_project(app_env, capsys):
    from app.cli import main

    main(["setup-demo", "--password", "demo-pass-123"])
    users, projects, tags, creates, _ = _state()
    assert users == {"eng1": "engineer", "appr1": "approver"}
    assert projects == ["DSP-DEMO"] and tags == ["P-101"]
    assert len(creates) == 2  # every user creation is audited (P7)
    assert "Setup complete" in capsys.readouterr().out


def test_setup_demo_users_can_log_in(app_env):
    from fastapi.testclient import TestClient

    from app.cli import main
    from app.main import create_app

    main(["setup-demo", "--password", "demo-pass-123"])
    c = TestClient(create_app())
    for username in ("eng1", "appr1"):
        r = c.post("/api/v1/auth/login", json={"username": username, "password": "demo-pass-123"})
        assert r.status_code == 200, r.text


def test_setup_demo_is_rerunnable_and_keeps_passwords(app_env, capsys):
    from app.cli import main

    main(["setup-demo", "--password", "first-pass-1"])
    *_, before = _state()
    main(["setup-demo", "--password", "other-pass-2"])
    users, projects, tags, creates, after = _state()
    assert after == before  # existing users are not touched
    assert len(creates) == 2 and projects == ["DSP-DEMO"] and tags == ["P-101"]
    assert "already exists (password unchanged)" in capsys.readouterr().out


def test_setup_demo_rejects_short_password(app_env):
    from app.cli import main

    with pytest.raises(SystemExit):
        main(["setup-demo", "--password", "short"])
    users, *_ = _state()
    assert users == {}


def test_create_user_still_refuses_duplicates(app_env):
    from app.cli import main

    main(["create-user", "--username", "x1", "--role", "viewer", "--password", "long-enough-1"])
    with pytest.raises(SystemExit, match="already exists"):
        main(["create-user", "--username", "x1", "--role", "viewer", "--password", "long-enough-1"])
