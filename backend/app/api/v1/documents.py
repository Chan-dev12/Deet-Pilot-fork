"""Documents, jobs, extracted fields, conflicts."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import jobs
from app.api.deps import engineer, viewer
from app.api.v1.core import _equipment, _project
from app.api.v1.http import content_disposition
from app.db import get_db
from app.errors import not_found, unprocessable
from app.llm.factory import get_llm_status
from app.models import Document, FieldConflict, ProcessingJob, User
from app.schemas import requests as rq
from app.services import documents as svc
from app.services import serialize as ser
from app.services.exports import document_bytes
from app.settings import get_settings

router = APIRouter()


def _doc(db: Session, did: str) -> Document:
    d = db.get(Document, did)
    if d is None:
        raise not_found("Document")
    return d


@router.get("/projects/{pid}/documents")
def list_documents(
    pid: str,
    equipment_id: str | None = None,
    role: str | None = None,
    _: User = Depends(viewer),
    db: Session = Depends(get_db),
) -> list[dict]:
    _project(db, pid)
    q = select(Document).where(Document.project_id == pid)
    if equipment_id:
        q = q.where(Document.equipment_id == equipment_id)
    if role:
        q = q.where(Document.role == role)
    return [ser.document(db, d) for d in db.scalars(q.order_by(Document.created_at.desc()))]


@router.post("/projects/{pid}/documents", status_code=201)
async def upload_document(
    pid: str,
    file: UploadFile = File(...),
    role: str = Form(...),
    equipment_id: str | None = Form(default=None),
    user: User = Depends(engineer),
    db: Session = Depends(get_db),
) -> dict:
    project = _project(db, pid)
    if role == "vendor_offer":
        raise unprocessable("Upload vendor offers from Vendor Compliance.")
    if not equipment_id:
        raise unprocessable("Choose the equipment tag the document belongs to.")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    doc = svc.store_upload(
        db,
        user,
        project,
        filename=file.filename or "upload",
        data=data,
        role=role,
        equipment_id=equipment_id,
    )
    job = svc.enqueue_extraction(db, user, doc)
    db.commit()
    jobs.start(job.id)
    db.refresh(doc)
    return ser.document(db, doc)


@router.get("/documents/{did}")
def get_document(did: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    return ser.document(db, _doc(db, did))


@router.get("/documents/{did}/file")
def get_file(did: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> Response:
    d = _doc(db, did)
    return Response(
        document_bytes(d),
        media_type=d.media_type,
        headers={
            "Content-Disposition": content_disposition("inline", d.filename),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/documents/{did}/content")
def get_content(did: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    d = _doc(db, did)
    content = svc.read_content(d)
    data = content.model_dump(mode="json")
    for row in data["rows"]:
        for cell in row["cells"]:
            loc = cell["location"]
            cell["label"] = _label(loc)
    return data


def _label(loc: dict) -> str:
    from app.engines.types import SourceLocation

    return SourceLocation.model_validate(loc).label()


@router.post("/documents/{did}/extract")
def extract(did: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    job = svc.enqueue_extraction(db, user, _doc(db, did))
    db.commit()
    jobs.start(job.id)
    db.refresh(job)
    return ser.job(job)


@router.post("/documents/{did}/remove")
def remove(
    did: str, body: rq.Reason, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    d = svc.remove(db, user, _doc(db, did), body.reason)
    db.commit()
    return ser.document(db, d)


@router.get("/jobs/{jid}")
def get_job(jid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    j = db.get(ProcessingJob, jid)
    if j is None:
        raise not_found("Job")
    return ser.job(j)


@router.get("/equipment/{eid}/extracted-fields")
def extracted_fields(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    _equipment(db, eid)
    model = get_llm_status(get_settings()).get("model")
    return [ser.extracted_field(db, f, model) for f in svc.active_fields(db, eid)]


def _conflict_dict(db: Session, c: FieldConflict) -> dict:
    from app import domain
    from app.models import ExtractedField

    fdef = domain.schema().by_key().get(c.field_key)
    cands = [
        ser.extracted_field(db, f)
        for f in (db.get(ExtractedField, i) for i in c.candidate_ids)
        if f is not None
    ]
    return {
        "id": c.id,
        "field_key": c.field_key,
        "display_name": fdef.name if fdef else c.field_key,
        "summary": c.summary,
        "status": c.status,
        "candidates": cands,
        "chosen_extracted_field_id": c.chosen_extracted_field_id,
        "resolved_by_name": ser.username(db, c.resolved_by),
        "resolution_reason": c.resolution_reason,
    }


@router.get("/equipment/{eid}/conflicts")
def conflicts(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    _equipment(db, eid)
    return [
        _conflict_dict(db, c)
        for c in db.scalars(
            select(FieldConflict)
            .where(FieldConflict.equipment_id == eid)
            .order_by(FieldConflict.field_key)
        )
    ]


@router.post("/conflicts/{cid}/resolve")
def resolve(
    cid: str,
    body: rq.ConflictResolve,
    user: User = Depends(engineer),
    db: Session = Depends(get_db),
) -> dict:
    c = db.get(FieldConflict, cid)
    if c is None:
        raise not_found("Conflict")
    svc.resolve_conflict(db, user, c, body.chosen_extracted_field_id, body.reason)
    db.commit()
    return _conflict_dict(db, c)
