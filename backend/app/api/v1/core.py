"""Auth, system, dashboard, projects, equipment, audit, comments."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, domain
from app.api.deps import SESSION_COOKIE, admin, current_user, engineer, viewer
from app.db import get_db
from app.engines import compliance as compliance_engine
from app.engines import tbe as tbe_engine
from app.errors import ApiError, not_found
from app.llm.factory import get_llm_status
from app.models import AuditLog, Comment, Equipment, Project, User, UserSession
from app.schemas import requests as rq
from app.security import new_token, token_hash, verify_password
from app.services import projects as proj
from app.services import serialize as ser
from app.settings import get_settings

router = APIRouter()


# ----- auth -----------------------------------------------------------------------------------


@router.post("/auth/login")
def login(body: rq.Login, response: Response, db: Session = Depends(get_db)) -> dict:
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        audit.record(
            db,
            None,
            "auth.login_failed",
            "user",
            user.id if user else None,
            after={"username": body.username},
        )
        db.commit()
        raise ApiError(401, "Login failed", "Wrong username or password.")
    token = new_token()
    settings = get_settings()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=token_hash(token),
            expires_at=datetime.now(UTC) + timedelta(hours=settings.session_hours),
        )
    )
    audit.record(db, user, "auth.login", "user", user.id)
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
        max_age=settings.session_hours * 3600,
        path="/",
    )
    return ser.user(user)


@router.post("/auth/logout", status_code=204)
def logout(
    response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    for s in db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ):
        s.revoked_at = datetime.now(UTC)
    audit.record(db, user, "auth.logout", "user", user.id)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.status_code = 204
    return response


@router.get("/auth/me")
def me(user: User = Depends(current_user)) -> dict:
    return ser.user(user)


@router.get("/users")
def users(_: User = Depends(admin), db: Session = Depends(get_db)) -> list[dict]:
    return [ser.user(u) for u in db.scalars(select(User).order_by(User.username))]


# ----- system ---------------------------------------------------------------------------------


@router.get("/system/status")
def system_status(_: User = Depends(viewer)) -> dict:
    settings = get_settings()
    schema = domain.schema()
    return {
        "version": "0.1.0-mvp",
        "database": "postgresql" if settings.database_url.startswith("postgresql") else "sqlite",
        "schema_version": schema.version,
        "schema_label": schema.label,
        "llm": get_llm_status(settings),
    }


@router.get("/system/config")
def system_config(_: User = Depends(viewer)) -> dict:
    schema = domain.schema()
    tbe = tbe_engine.load_default_config(domain.config_dir())
    return {
        "schema": schema.model_dump(mode="json"),
        "validation_rules": domain.load_yaml("rules/validation.yaml"),
        "derivation_rules": domain.load_yaml("rules/derivation.yaml"),
        "compliance_items": domain.load_yaml("compliance/items.yaml"),
        "not_checked_fields": compliance_engine.not_checked_fields(schema, domain.config_dir()),
        "demo_assumptions": domain.demo_assumptions(),
        "tbe_default": tbe.model_dump(mode="json"),
    }


@router.get("/dashboard")
def dashboard(_: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    return proj.dashboard(db)


# ----- projects & equipment -------------------------------------------------------------------


def _project(db: Session, pid: str) -> Project:
    p = db.get(Project, pid)
    if p is None:
        raise not_found("Project")
    return p


def _equipment(db: Session, eid: str) -> Equipment:
    e = db.get(Equipment, eid)
    if e is None:
        raise not_found("Equipment")
    return e


@router.get("/projects")
def list_projects(_: User = Depends(viewer), db: Session = Depends(get_db)) -> list[dict]:
    return [ser.project(db, p) for p in db.scalars(select(Project).order_by(Project.code))]


@router.post("/projects", status_code=201)
def create_project(
    body: rq.ProjectCreate, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    p = proj.create_project(db, user, body.model_dump())
    db.commit()
    return ser.project(db, p)


@router.get("/projects/{pid}")
def get_project(pid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    return ser.project(db, _project(db, pid))


@router.patch("/projects/{pid}")
def update_project(
    pid: str, body: rq.ProjectUpdate, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    p = proj.update_project(db, user, _project(db, pid), body.model_dump(exclude_unset=True))
    db.commit()
    return ser.project(db, p)


@router.get("/projects/{pid}/equipment")
def list_equipment(pid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    _project(db, pid)
    return [
        proj.equipment_summary(db, e)
        for e in db.scalars(
            select(Equipment).where(Equipment.project_id == pid).order_by(Equipment.tag)
        )
    ]


@router.post("/projects/{pid}/equipment", status_code=201)
def create_equipment(
    pid: str,
    body: rq.EquipmentCreate,
    user: User = Depends(engineer),
    db: Session = Depends(get_db),
) -> dict:
    e = proj.create_equipment(db, user, _project(db, pid), body.model_dump())
    db.commit()
    return ser.equipment(e)


@router.get("/equipment/{eid}")
def get_equipment(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    return proj.equipment_summary(db, _equipment(db, eid))


@router.get("/equipment/{eid}/workflow")
def get_workflow(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    return proj.workflow(db, _equipment(db, eid))


# ----- audit & comments -----------------------------------------------------------------------


@router.get("/audit")
def list_audit(
    project_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    _: User = Depends(viewer),
    db: Session = Depends(get_db),
) -> dict:
    q = select(AuditLog)
    if project_id:
        q = q.where(AuditLog.project_id == project_id)
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(AuditLog.id.desc()).limit(min(limit, 200)).offset(max(offset, 0)))
    return {"total": total or 0, "items": [ser.audit_entry(a) for a in rows]}


@router.get("/comments")
def list_comments(
    entity_type: str, entity_id: str, _: User = Depends(viewer), db: Session = Depends(get_db)
) -> list[dict]:
    rows = db.scalars(
        select(Comment)
        .where(Comment.entity_type == entity_type, Comment.entity_id == entity_id)
        .order_by(Comment.created_at)
    )
    return [
        {
            "id": c.id,
            "body": c.body,
            "user_name": ser.username(db, c.user_id),
            "created_at": ser.iso(c.created_at),
        }
        for c in rows
    ]


@router.post("/comments", status_code=201)
def add_comment(
    body: rq.CommentCreate, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    c = Comment(
        entity_type=body.entity_type, entity_id=body.entity_id, body=body.body, user_id=user.id
    )
    db.add(c)
    db.flush()
    audit.record(
        db,
        user,
        "comment.add",
        body.entity_type,
        body.entity_id,
        after={"comment_id": c.id, "body": body.body},
    )
    db.commit()
    return {
        "id": c.id,
        "body": c.body,
        "user_name": user.username,
        "created_at": ser.iso(c.created_at),
    }
