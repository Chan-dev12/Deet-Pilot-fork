"""Minimal job runner over ``processing_jobs`` (D25): background thread, or inline in tests."""

from __future__ import annotations

import logging
import threading
import traceback
from collections.abc import Callable
from pathlib import Path

from sqlalchemy.orm import Session

from app import audit
from app.db import get_sessionmaker, utcnow
from app.models import ProcessingJob, User
from app.settings import get_settings

log = logging.getLogger(__name__)

JobFn = Callable[[Session, ProcessingJob], dict]
_REGISTRY: dict[str, JobFn] = {}
_LOCK = threading.Lock()  # SQLite: one writer job at a time


def register(kind: str) -> Callable[[JobFn], JobFn]:
    def _wrap(fn: JobFn) -> JobFn:
        _REGISTRY[kind] = fn
        return fn

    return _wrap


def enqueue(
    db: Session,
    kind: str,
    target_type: str,
    target_id: str,
    *,
    project_id: str | None,
    user: User | None,
) -> ProcessingJob:
    """Create the job row (caller commits), then call ``start(job.id)`` after commit."""
    job = ProcessingJob(
        kind=kind,
        target_type=target_type,
        target_id=target_id,
        project_id=project_id,
        created_by=user.id if user else None,
        status="queued",
    )
    db.add(job)
    db.flush()
    return job


def start(job_id: str) -> None:
    if get_settings().jobs_inline:
        run(job_id)
    else:
        threading.Thread(target=run, args=(job_id,), daemon=True, name=f"job-{job_id}").start()


def safe_error_message(exc: BaseException, job_id: str) -> str:
    """User-facing failure text that never carries document content.

    Exception messages (for example a pydantic ``ValidationError``'s ``input_value``) can quote the
    document being processed, so only the exception type is kept, plus a fixed hint.
    """
    return (
        f"{type(exc).__name__}: the job failed (job {job_id}). The error text is withheld "
        "because it may quote document content."
    )


def _log_failure(job_id: str, exc: BaseException) -> None:
    # Exception type and code location only: never str(exc) or a traceback with its message.
    frames = traceback.extract_tb(exc.__traceback__)
    where = f"{Path(frames[-1].filename).name}:{frames[-1].lineno}" if frames else "unknown"
    log.error("job %s failed: %s at %s", job_id, type(exc).__name__, where)


def _record_failure(db: Session, job_id: str, exc: BaseException) -> None:
    """Mark the job failed and write its audit row in the same transaction (P7)."""
    job = db.get(ProcessingJob, job_id)
    if job is None:
        return
    before = {"status": job.status}
    job.status = "failed"
    job.error = safe_error_message(exc, job_id)
    job.finished_at = utcnow()
    # The job runs on behalf of the user who enqueued it; no stored user means a system job.
    actor = db.get(User, job.created_by) if job.created_by else None
    audit.record(
        db,
        actor,
        "job.failed",
        "processing_job",
        job.id,
        project_id=job.project_id,
        before=before,
        after={
            "status": "failed",
            "kind": job.kind,
            "target_type": job.target_type,
            "target_id": job.target_id,
            "error": job.error,
        },
    )
    db.commit()


def run(job_id: str) -> None:
    with _LOCK:
        maker = get_sessionmaker()
        with maker() as db:
            job = db.get(ProcessingJob, job_id)
            if job is None:
                return
            job.status = "running"
            job.started_at = utcnow()
            db.commit()
            try:
                fn = _REGISTRY[job.kind]
                result = fn(db, job)
                job.status = "succeeded"
                job.result = result or {}
                job.finished_at = utcnow()
                db.commit()
            except Exception as exc:  # noqa: BLE001 - recorded on the job, shown to the user
                db.rollback()
                _log_failure(job_id, exc)
                _record_failure(db, job_id, exc)
