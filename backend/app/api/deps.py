"""FastAPI dependencies: DB session, current user, role checks."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import Cookie, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError, forbidden
from app.models import User, UserSession
from app.security import token_hash

SESSION_COOKIE = "dsp_session"
ROLE_RANK = {"viewer": 0, "engineer": 1, "approver": 2, "admin": 3}


def current_user(
    db: Session = Depends(get_db), dsp_session: str | None = Cookie(default=None)
) -> User:
    if not dsp_session:
        raise ApiError(401, "Not authenticated", "Please log in.")
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == token_hash(dsp_session)))
    now = datetime.now(UTC)
    if sess is None or sess.revoked_at is not None or sess.expires_at < now:
        raise ApiError(401, "Not authenticated", "Session expired. Please log in again.")
    user = db.get(User, sess.user_id)
    if user is None or not user.is_active:
        raise ApiError(401, "Not authenticated", "User is not active.")
    return user


def require(role: str) -> Callable[[User], User]:
    """Minimum global role (viewer < engineer < approver < admin)."""

    def _dep(user: User = Depends(current_user)) -> User:
        if ROLE_RANK.get(user.role, -1) < ROLE_RANK[role]:
            raise forbidden(f"This action needs the {role} role.")
        return user

    return _dep


viewer = require("viewer")
engineer = require("engineer")
approver = require("approver")
admin = require("admin")
