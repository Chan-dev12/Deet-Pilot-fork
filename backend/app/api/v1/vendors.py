"""Vendors, offers, compliance, clarifications, deviations, TBE."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import jobs
from app.api.deps import approver, engineer, viewer
from app.api.v1.core import _equipment, _project
from app.api.v1.mds import download
from app.db import get_db
from app.errors import not_found
from app.models import (
    ClarificationQuestion,
    ComplianceResult,
    ComplianceRun,
    DeviationRecord,
    TbeConfiguration,
    TbeEvaluation,
    User,
    Vendor,
    VendorExtractedField,
    VendorOffer,
)
from app.schemas import requests as rq
from app.services import compliance as comp
from app.services import exports as export_svc
from app.services import serialize as ser
from app.services import tbe as tbe_svc
from app.settings import get_settings

router = APIRouter()


# ----- vendors & offers -----------------------------------------------------------------------


@router.get("/projects/{pid}/vendors")
def vendors(pid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    _project(db, pid)
    return [
        {"id": v.id, "name": v.name}
        for v in db.scalars(select(Vendor).where(Vendor.project_id == pid).order_by(Vendor.name))
    ]


@router.post("/projects/{pid}/vendors", status_code=201)
def create_vendor(
    pid: str, body: rq.VendorCreate, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    _project(db, pid)
    v = comp.get_or_create_vendor(db, user, pid, body.name)
    db.commit()
    return {"id": v.id, "name": v.name}


@router.get("/equipment/{eid}/offers")
def offers(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    _equipment(db, eid)
    return [
        comp.offer_dict(db, o)
        for o in db.scalars(
            select(VendorOffer)
            .where(VendorOffer.equipment_id == eid)
            .order_by(VendorOffer.created_at)
        )
    ]


@router.post("/equipment/{eid}/offers", status_code=201)
async def create_offer(
    eid: str,
    vendor_name: str = Form(...),
    reference: str | None = Form(None),
    file: UploadFile = File(...),
    user: User = Depends(engineer),
    db: Session = Depends(get_db),
) -> dict:
    eq = _equipment(db, eid)
    data = await file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    offer = comp.create_offer(db, user, eq, vendor_name, reference, file.filename or "offer", data)
    db.commit()
    return comp.offer_dict(db, offer)


@router.get("/offers/{oid}")
def get_offer(oid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    offer = comp.get_offer(db, oid)
    from app.models import Document

    docs = db.scalars(select(Document).where(Document.vendor_offer_id == offer.id))
    fields = db.scalars(
        select(VendorExtractedField).where(
            VendorExtractedField.vendor_offer_id == offer.id,
            VendorExtractedField.status != "superseded",
        )
    )
    return {
        **comp.offer_dict(db, offer),
        "documents": [ser.document(db, d) for d in docs],
        "extracted_fields": [ser.extracted_field(db, f) for f in fields],
    }


@router.post("/offers/{oid}/compliance-runs", status_code=202)
def run_compliance(oid: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    job = comp.enqueue_run(db, user, comp.get_offer(db, oid))
    db.commit()
    jobs.start(job.id)
    db.refresh(job)
    return ser.job(job)


@router.get("/offers/{oid}/compliance")
def offer_compliance(oid: str, _: User = Depends(viewer), db: Session = Depends(get_db)):
    run = comp.current_run(db, comp.get_offer(db, oid))
    return comp.run_dict(db, run) if run else None


def _run(db: Session, run_id: str) -> ComplianceRun:
    r = db.get(ComplianceRun, run_id)
    if r is None:
        raise not_found("Compliance run")
    return r


@router.get("/compliance-runs/{run_id}")
def get_run(run_id: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> dict:
    return comp.run_dict(db, _run(db, run_id))


@router.get("/compliance-runs/{run_id}/export")
def export_run(
    run_id: str, user: User = Depends(viewer), db: Session = Depends(get_db)
) -> Response:
    data, name, media = export_svc.compliance_export(db, user, _run(db, run_id))
    db.commit()
    return download(data, name, media)


def _result(db: Session, rid: str) -> ComplianceResult:
    r = db.get(ComplianceResult, rid)
    if r is None:
        raise not_found("Compliance result")
    return r


@router.post("/compliance-results/{rid}/confirm")
def confirm(rid: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    res = comp.confirm(db, user, _result(db, rid))
    db.commit()
    return comp.result_dict(db, res)


@router.post("/compliance-results/{rid}/override")
def override(
    rid: str, body: rq.Override, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    res = comp.override(db, user, _result(db, rid), body.classification, body.reason)
    db.commit()
    return comp.result_dict(db, res)


# ----- registers ------------------------------------------------------------------------------


@router.get("/equipment/{eid}/clarifications")
def clarifications(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    _equipment(db, eid)
    out = []
    for offer, run in comp.equipment_runs(db, eid):
        vendor = db.get(Vendor, offer.vendor_id)
        for res in db.scalars(
            select(ComplianceResult)
            .where(ComplianceResult.run_id == run.id)
            .order_by(ComplianceResult.order)
        ):
            q = db.scalar(
                select(ClarificationQuestion).where(ClarificationQuestion.result_id == res.id)
            )
            if q:
                out.append(
                    {
                        "id": q.id,
                        "vendor_name": vendor.name,
                        "offer_id": offer.id,
                        "item_key": res.item_key,
                        "title": res.title,
                        "classification": res.effective_classification,
                        "text": q.text,
                        "needed": q.needed,
                        "status": q.status,
                    }
                )
    return out


@router.patch("/clarifications/{cid}")
def update_clarification(
    cid: str,
    body: rq.ClarificationUpdate,
    user: User = Depends(engineer),
    db: Session = Depends(get_db),
) -> dict:
    q = db.get(ClarificationQuestion, cid)
    if q is None:
        raise not_found("Clarification")
    comp.set_clarification_status(db, user, q, body.status)
    db.commit()
    return {"id": q.id, "text": q.text, "needed": q.needed, "status": q.status}


@router.get("/equipment/{eid}/deviations")
def deviations(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    _equipment(db, eid)
    out = []
    for _offer, run in comp.equipment_runs(db, eid):
        out += [
            comp.deviation_dict(db, d)
            for d in db.scalars(select(DeviationRecord).where(DeviationRecord.run_id == run.id))
        ]
    return sorted(out, key=lambda d: d["number"])


@router.post("/deviations/{did}/confirm-severity")
def confirm_severity(
    did: str,
    body: rq.SeverityConfirm,
    user: User = Depends(engineer),
    db: Session = Depends(get_db),
) -> dict:
    d = db.get(DeviationRecord, did)
    if d is None:
        raise not_found("Deviation")
    comp.confirm_severity(db, user, d, body.severity, body.comment)
    db.commit()
    return comp.deviation_dict(db, d)


@router.get("/equipment/{eid}/registers/export")
def export_registers(eid: str, user: User = Depends(viewer), db: Session = Depends(get_db)):
    data, name, media = export_svc.registers_export(db, user, _equipment(db, eid))
    db.commit()
    return download(data, name, media)


# ----- TBE ------------------------------------------------------------------------------------


@router.get("/projects/{pid}/tbe-configurations")
def tbe_configs(pid: str, _: User = Depends(viewer), db: Session = Depends(get_db)) -> list:
    """Read-only: lists saved configurations, or the unsaved DA-010 default."""
    _project(db, pid)
    return tbe_svc.list_configs(db, pid)


@router.post("/projects/{pid}/tbe-configurations", status_code=201)
def create_tbe_config(
    pid: str, body: rq.TbeConfigBody, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    _project(db, pid)
    c = tbe_svc.save_config(db, user, pid, body.model_dump())
    db.commit()
    return tbe_svc.config_dict(c)


@router.put("/tbe-configurations/{cid}")
def update_tbe_config(
    cid: str, body: rq.TbeConfigBody, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    if cid.startswith(tbe_svc.DEFAULT_ID_PREFIX):
        # Editing the unsaved DA-010 default: save it first (audited), then apply the edit.
        pid = cid[len(tbe_svc.DEFAULT_ID_PREFIX) :]
        _project(db, pid)
        c = tbe_svc.ensure_default_config(db, user, pid)
    else:
        c = db.get(TbeConfiguration, cid)
    if c is None:
        raise not_found("TBE configuration")
    tbe_svc.save_config(db, user, c.project_id, body.model_dump(), existing=c)
    db.commit()
    return tbe_svc.config_dict(c)


def _tbe(db: Session, tid: str) -> TbeEvaluation:
    t = db.get(TbeEvaluation, tid)
    if t is None:
        raise not_found("TBE")
    return t


@router.get("/equipment/{eid}/tbe")
def get_tbe(eid: str, _: User = Depends(viewer), db: Session = Depends(get_db)):
    ev = tbe_svc.current(db, _equipment(db, eid))
    return tbe_svc.evaluation_dict(db, ev) if ev else None


@router.post("/equipment/{eid}/tbe")
def create_tbe(
    eid: str, body: rq.TbeCreate, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    ev = tbe_svc.create_or_recalculate(db, user, _equipment(db, eid), body.configuration_id)
    db.commit()
    return tbe_svc.evaluation_dict(db, ev)


@router.post("/tbe-evaluations/{tid}/recalculate")
def recalc(tid: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    ev = tbe_svc.recalculate(db, user, _tbe(db, tid))
    db.commit()
    return tbe_svc.evaluation_dict(db, ev)


@router.patch("/tbe-evaluations/{tid}")
def edit_tbe(
    tid: str, body: rq.TbeText, user: User = Depends(engineer), db: Session = Depends(get_db)
) -> dict:
    ev = tbe_svc.update_text(db, user, _tbe(db, tid), body.model_dump(exclude_unset=True))
    db.commit()
    return tbe_svc.evaluation_dict(db, ev)


@router.post("/tbe-evaluations/{tid}/submit")
def submit_tbe(tid: str, user: User = Depends(engineer), db: Session = Depends(get_db)) -> dict:
    ev = tbe_svc.submit(db, user, _tbe(db, tid))
    db.commit()
    return tbe_svc.evaluation_dict(db, ev)


@router.post("/tbe-evaluations/{tid}/approve")
def approve_tbe(tid: str, user: User = Depends(approver), db: Session = Depends(get_db)) -> dict:
    ev = tbe_svc.approve(db, user, _tbe(db, tid))
    db.commit()
    return tbe_svc.evaluation_dict(db, ev)


@router.get("/tbe-evaluations/{tid}/export")
def export_tbe(
    tid: str,
    format: Literal["xlsx", "pdf"] = "xlsx",
    user: User = Depends(viewer),
    db: Session = Depends(get_db),
) -> Response:
    data, name, media = export_svc.tbe_export(db, user, _tbe(db, tid), format)
    db.commit()
    return download(data, name, media)
