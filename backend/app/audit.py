"""Append-only audit log and immutability guards (D11, D19)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models import AuditLog, MdsFieldValue, MdsRevision, User


class ImmutableError(RuntimeError):
    """Raised when code tries to change an audit row or an approved MDS revision."""


def jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v) for v in value]
    return value


def snapshot(obj: Any, fields: list[str] | None = None) -> dict:
    """Column values of an ORM object as JSON-safe dict (for before/after)."""
    mapper = inspect(obj).mapper
    keys = fields or [c.key for c in mapper.column_attrs]
    return {k: jsonable(getattr(obj, k)) for k in keys}


def record(
    db: Session,
    actor: User | None,
    action: str,
    entity_type: str,
    entity_id: str | None,
    *,
    project_id: str | None = None,
    before: dict | None = None,
    after: dict | None = None,
    reason: str | None = None,
) -> AuditLog:
    """Add an audit row to the current transaction (caller commits with the change)."""
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_name=actor.username if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        project_id=project_id,
        before=jsonable(before) if before is not None else None,
        after=jsonable(after) if after is not None else None,
        reason=reason,
    )
    db.add(entry)
    return entry


_REVISION_MUTABLE_AFTER_APPROVAL = {"state", "issued_by", "issued_at", "updated_at"}


@event.listens_for(Session, "before_flush")
def _guard(session: Session, _ctx, _instances) -> None:  # pragma: no branch
    for obj in session.dirty:
        if isinstance(obj, AuditLog) and session.is_modified(obj):
            raise ImmutableError("audit_logs rows are append-only")
        if isinstance(obj, MdsRevision):
            state_hist = inspect(obj).attrs.state.history
            original_state = state_hist.deleted[0] if state_hist.deleted else obj.state
            if original_state in ("approved", "superseded"):
                changed = {
                    a.key for a in inspect(obj).attrs if a.history.has_changes()
                } - _REVISION_MUTABLE_AFTER_APPROVAL
                if changed:
                    raise ImmutableError(
                        f"approved revision is immutable (changed: {sorted(changed)})"
                    )
                if original_state == "superseded" and state_hist.has_changes():
                    raise ImmutableError("superseded revision cannot change state")
        if isinstance(obj, MdsFieldValue) and session.is_modified(obj):
            rev = session.get(MdsRevision, obj.revision_id)
            if rev is not None and rev.state not in ("draft",):
                raise ImmutableError(
                    "MDS field values can only change while the revision is a draft"
                )
    for obj in session.deleted:
        if isinstance(obj, AuditLog):
            raise ImmutableError("audit_logs rows cannot be deleted")
        if isinstance(obj, (MdsRevision, MdsFieldValue)):
            raise ImmutableError("MDS revisions and values are never deleted")
