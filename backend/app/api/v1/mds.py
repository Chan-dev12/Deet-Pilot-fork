"""MDS revisions: draft, review actions, gate, lifecycle, exports."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import approver, engineer, viewer
from app.api.v1.core import _equipment
from app.api.v1.http import content_disposition
from app.db import get_db
from app.errors import not_found
from app.models import MdsRevision, User
from app.schemas import requests as rq
from app.services import exports as export_svc
from app.services import mds as svc

router = APIRouter()


def _rev(db: Session, rid: str) -> MdsRevision:
    r = db.get(MdsRevision, rid)
    if r is None:
        raise not_found("MDS revision")
    return r


def download(data: bytes, filename: str, media: str) -> Response:
    return Response(
        data,
        media_type=media,
        headers={
            "Content-Disposition": content_disposition("attachment", filename),
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/equipment/{eid}/mds")
def get_mds(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    eq = _equipment(db, eid)
    from sqlalchemy import select

    from app.models import MdsDocument

    doc = db.scalar(select(MdsDocument).where(MdsDocument.equipment_id == eq.id))
    if doc is None:
        return {"mds_document_id": None, "revisions": [], "current_revision_id": None}
    revs = svc.revisions(db, doc)
    live = [r for r in revs if r.state != "discarded"]
    return {
        "mds_document_id": doc.id,
        "revisions": [svc.summary(db, r) for r in revs],
        "current_revision_id": live[-1].id if live else None,
    }


@router.post("/equipment/{eid}/mds/drafts", status_code=201)
def create_draft(eid: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    rev = svc.create_draft(db, user, _equipment(db, eid))
    db.commit()
    return svc.revision_dict(db, rev)


@router.get("/mds-revisions/{rid}")
def get_revision(rid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    return svc.revision_dict(db, _rev(db, rid))


@router.post("/mds-revisions/{rid}/fields/{field_key}")
def field_action(
    rid: str,
    field_key: str,
    body: rq.FieldAction,
    user: User = Depends(engineer),
    db: Session = Depends(get_db),
) -> dict:
    fv = svc.field_action(db, user, _rev(db, rid), field_key, body.model_dump())
    db.commit()
    return svc.field_dict(db, fv)


@router.post("/mds-revisions/{rid}/validate")
def validate(rid: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    rev = _rev(db, rid)
    svc._require_draft(rev)
    svc.recompute(db, rev)
    from app import audit

    audit.record(db, user, "mds.validate", "mds_revision", rev.id)
    db.commit()
    return svc.revision_dict(db, rev)


@router.get("/mds-revisions/{rid}/gate")
def gate(rid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    return svc.gate(db, _rev(db, rid))


@router.post("/mds-revisions/{rid}/submit")
def submit(
    rid: str, body: rq.Comment, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    rev = svc.submit(db, user, _rev(db, rid), body.comment)
    db.commit()
    return svc.revision_dict(db, rev)


@router.post("/mds-revisions/{rid}/approve")
def approve(
    rid: str, body: rq.Approve, user: User = Depends(approver), db: Session = Depends(get_db)
) -> dict:
    rev = svc.approve(db, user, _rev(db, rid), body.content_sha256, body.comment)
    db.commit()
    return svc.revision_dict(db, rev)


@router.post("/mds-revisions/{rid}/return")
def return_to_draft(
    rid: str, body: rq.Reason, user: User = Depends(approver), db: Session = Depends(get_db)
) -> dict:
    rev = svc.return_to_draft(db, user, _rev(db, rid), body.reason)
    db.commit()
    return svc.revision_dict(db, rev)


@router.post("/mds-revisions/{rid}/discard")
def discard(
    rid: str, body: rq.Reason, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    rev = svc.discard(db, user, _rev(db, rid), body.reason)
    db.commit()
    return svc.revision_dict(db, rev)


@router.post("/mds-revisions/{rid}/issue")
def issue(rid: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    rev = svc.issue(db, user, _rev(db, rid))
    db.commit()
    return svc.revision_dict(db, rev)


@router.post("/mds-revisions/{rid}/new-draft", status_code=201)
def new_draft(rid: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    rev = svc.new_draft_from(db, user, _rev(db, rid))
    db.commit()
    return svc.revision_dict(db, rev)


@router.get("/mds-revisions/{rid}/history")
def history(rid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    return svc.history(db, _rev(db, rid))


@router.get("/mds-revisions/{rid}/export")
def export(
    rid: str,
    format: Literal["xlsx", "pdf"] = "xlsx",
    user: User = Depends(viewer),
    db: Session = Depends(get_db),
) -> Response:
    data, name, media = export_svc.mds_export(db, user, _rev(db, rid), format)
    db.commit()
    return download(data, name, media)
