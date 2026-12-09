"""Job failure path: no document text in logs or job.error (F3), and an audit row (P7)."""

from __future__ import annotations

import logging

import pytest
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from app import jobs
from app.db import get_sessionmaker
from app.models import AuditLog, ProcessingJob, User

SECRET = "Vendor confidential: impeller 316SS rated 123.4 m3/h"


class _Answer(BaseModel):
    value: int


def _fail_with_document_text(db, job) -> dict:
    try:
        _Answer.model_validate({"value": SECRET})
    except ValidationError:
        raise  # its str() quotes the document text as input_value
    return {}


def _make_user(db, username: str = "eng-jobs") -> User:
    user = User(username=username, display_name=username, password_hash="x", role="engineer")
    db.add(user)
    db.commit()
    return user


def _enqueue(kind: str, user_id: str | None) -> str:
    with get_sessionmaker()() as db:
        user = db.get(User, user_id) if user_id else None
        job = jobs.enqueue(db, kind, "document", "doc-1", project_id=None, user=user)
        db.commit()
        return job.id


@pytest.fixture()
def failing_kind(app_env, monkeypatch):
    monkeypatch.setitem(jobs._REGISTRY, "test_fail", _fail_with_document_text)
    return "test_fail"


def test_failure_hides_document_text_and_is_audited(failing_kind, caplog) -> None:
    with get_sessionmaker()() as db:
        user_id = _make_user(db).id
    # Control: the raw exception text really does carry the document content.
    with pytest.raises(ValidationError) as info:
        _fail_with_document_text(None, None)
    assert "316SS" in str(info.value)  # pydantic truncates long input_value; part is quoted

    job_id = _enqueue(failing_kind, user_id)
    with caplog.at_level(logging.DEBUG, logger="app.jobs"):
        jobs.run(job_id)

    with get_sessionmaker()() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "failed" and job.finished_at is not None
        assert job.error.startswith("ValidationError: the job failed")
        assert SECRET not in job.error and "316SS" not in job.error
        rows = db.scalars(
            select(AuditLog).where(AuditLog.entity_id == job_id, AuditLog.action == "job.failed")
        ).all()
        assert len(rows) == 1
        row = rows[0]
        assert row.entity_type == "processing_job"
        assert row.actor_id == user_id and row.actor_name == "eng-jobs"
        assert row.before == {"status": "running"}
        assert row.after["status"] == "failed" and row.after["kind"] == failing_kind
        assert row.after["target_type"] == "document" and row.after["target_id"] == "doc-1"
        assert SECRET not in str(row.after)

    records = [r for r in caplog.records if r.name == "app.jobs"]
    assert records, "the failure is logged"
    for r in records:
        text = r.getMessage() + (logging.Formatter().formatException(r.exc_info)
                                 if r.exc_info else "")
        assert SECRET not in text and "316SS" not in text
        assert r.exc_info is None
    assert any(job_id in r.getMessage() and "ValidationError" in r.getMessage()
               for r in records)


def test_failure_without_user_is_a_system_audit_row(failing_kind) -> None:
    job_id = _enqueue(failing_kind, None)
    jobs.run(job_id)
    with get_sessionmaker()() as db:
        row = db.scalars(select(AuditLog).where(AuditLog.entity_id == job_id)).one()
        assert row.action == "job.failed"
        assert row.actor_id is None and row.actor_name == "system"


def test_unknown_kind_fails_instead_of_hanging(app_env) -> None:
    job_id = _enqueue("no_such_kind", None)
    jobs.run(job_id)
    with get_sessionmaker()() as db:
        job = db.get(ProcessingJob, job_id)
        assert job.status == "failed" and job.error.startswith("KeyError:")
        assert db.scalars(select(AuditLog).where(AuditLog.entity_id == job_id)).one()


def test_failure_rolls_back_partial_work(app_env, monkeypatch) -> None:
    def half_done(db, job) -> dict:
        db.add(User(username="first", display_name="f", password_hash="x", role="viewer"))
        db.add(User(username="uncommitted", display_name="u", password_hash="x", role="viewer"))
        raise RuntimeError(SECRET)

    monkeypatch.setitem(jobs._REGISTRY, "test_half", half_done)
    job_id = _enqueue("test_half", None)
    jobs.run(job_id)
    with get_sessionmaker()() as db:
        leftover = select(User).where(User.username.in_(["first", "uncommitted"]))
        assert db.scalars(leftover).first() is None
        job = db.get(ProcessingJob, job_id)
        assert job.status == "failed" and SECRET not in job.error
