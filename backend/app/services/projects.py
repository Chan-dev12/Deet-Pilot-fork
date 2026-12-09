"""Projects, equipment, workflow stages, dashboard (all values from the database)."""

from __future__ import annotations

import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.errors import conflict, unprocessable
from app.models import (
    AuditLog,
    ComplianceResult,
    ComplianceRun,
    DeviationRecord,
    Document,
    Equipment,
    MdsDocument,
    MdsRevision,
    Project,
    TbeEvaluation,
    User,
    Vendor,
    VendorOffer,
)
from app.services import mds as mds_service
from app.services import serialize as ser

HP_POLICIES = (None, "mechanical", "electrical", "metric")


def _settings(raw: dict | None) -> dict:
    raw = raw or {}
    hp = raw.get("hp_means")
    if hp not in HP_POLICIES:
        raise unprocessable("hp_means must be mechanical, electrical, metric or empty.")
    return {"hp_means": hp} if hp else {}


def create_project(db: Session, user: User, body: dict) -> Project:
    code = (body.get("code") or "").strip()
    name = (body.get("name") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}", code):
        raise unprocessable("Code: 1-32 letters, digits, '-', '_' or '.'.")
    if not name:
        raise unprocessable("A project name is required.")
    if db.scalar(select(Project).where(Project.code == code)):
        raise conflict(f"Project code {code} already exists.")
    p = Project(
        code=code,
        name=name,
        client=body.get("client"),
        description=body.get("description"),
        settings=_settings(body.get("settings")),
        created_by=user.id,
    )
    db.add(p)
    db.flush()
    audit.record(
        db,
        user,
        "project.create",
        "project",
        p.id,
        project_id=p.id,
        after=audit.snapshot(p, ["code", "name", "client", "settings"]),
    )
    return p


def update_project(db: Session, user: User, p: Project, body: dict) -> Project:
    before = audit.snapshot(p, ["name", "client", "description", "settings"])
    for k in ("name", "client", "description"):
        if k in body and body[k] is not None:
            setattr(p, k, body[k])
    if "settings" in body and body["settings"] is not None:
        p.settings = _settings(body["settings"])
    audit.record(
        db,
        user,
        "project.update",
        "project",
        p.id,
        project_id=p.id,
        before=before,
        after=audit.snapshot(p, list(before)),
    )
    return p


def create_equipment(db: Session, user: User, p: Project, body: dict) -> Equipment:
    tag = (body.get("tag") or "").strip()
    if not tag:
        raise unprocessable("An equipment tag is required.")
    if db.scalar(select(Equipment).where(Equipment.project_id == p.id, Equipment.tag == tag)):
        raise conflict(f"Tag {tag} already exists in this project.")
    e = Equipment(project_id=p.id, tag=tag, service=body.get("service"))
    db.add(e)
    db.flush()
    audit.record(
        db,
        user,
        "equipment.create",
        "equipment",
        e.id,
        project_id=p.id,
        after={"tag": tag, "service": e.service},
    )
    return e


def _latest_revision(db: Session, eq: Equipment) -> MdsRevision | None:
    return db.scalar(
        select(MdsRevision)
        .join(MdsDocument)
        .where(MdsDocument.equipment_id == eq.id, MdsRevision.state != "discarded")
        .order_by(MdsRevision.number.desc())
        .limit(1)
    )


def equipment_summary(db: Session, eq: Equipment) -> dict:
    p = db.get(Project, eq.project_id)
    rev = _latest_revision(db, eq)
    tbe = db.scalar(
        select(TbeEvaluation)
        .where(TbeEvaluation.equipment_id == eq.id)
        .order_by(TbeEvaluation.created_at.desc())
        .limit(1)
    )
    docs = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(
            Document.equipment_id == eq.id,
            Document.status != "deleted",
            Document.role != "vendor_offer",
        )
    )
    offers = db.scalar(
        select(func.count()).select_from(VendorOffer).where(VendorOffer.equipment_id == eq.id)
    )
    return {
        **ser.equipment(eq),
        "project_code": p.code,
        "mds_state": rev.state if rev else None,
        "mds_label": mds_service.revision_label(rev) if rev else None,
        "document_count": docs or 0,
        "offer_count": offers or 0,
        "tbe_state": (("provisional " if tbe.provisional else "") + tbe.state) if tbe else None,
    }


def workflow(db: Session, eq: Equipment) -> dict:
    docs = list(
        db.scalars(
            select(Document).where(
                Document.equipment_id == eq.id,
                Document.status != "deleted",
                Document.role != "vendor_offer",
            )
        )
    )
    processed = [d for d in docs if d.status == "processed"]
    running = [d for d in docs if d.status in ("uploaded", "processing")]
    rev = _latest_revision(db, eq)
    approved = mds_service.latest_approved(db, eq.id)
    offers = list(db.scalars(select(VendorOffer).where(VendorOffer.equipment_id == eq.id)))
    runs = [r for r in (_cur_run(db, o) for o in offers) if r is not None]
    tbe = db.scalar(
        select(TbeEvaluation)
        .where(TbeEvaluation.equipment_id == eq.id)
        .order_by(TbeEvaluation.created_at.desc())
        .limit(1)
    )

    def st(key, title, state, detail):
        return {"key": key, "title": title, "state": state, "detail": detail}

    if processed:
        s1 = st(
            "pds_extraction",
            "PDS Extraction",
            "completed",
            f"{len(processed)} document(s) extracted",
        )
    elif running:
        s1 = st("pds_extraction", "PDS Extraction", "active", "Extraction in progress")
    else:
        s1 = st("pds_extraction", "PDS Extraction", "active", "Upload a PDS to start")
    if rev is None:
        s2 = st(
            "mds_generation",
            "MDS Generation",
            "pending" if not processed else "active",
            "No MDS draft yet" if processed else "Waiting for extracted data",
        )
    else:
        s2 = st("mds_generation", "MDS Generation", "completed", mds_service.revision_label(rev))
    if approved:
        s3 = st(
            "engineer_review",
            "Engineer Review",
            "completed",
            f"{mds_service.revision_label(approved)}",
        )
    elif rev is not None and rev.state in ("draft", "in_review"):
        g = mds_service.gate(db, rev)
        state = "active" if rev.state == "in_review" or g["ready"] else "blocked"
        detail = (
            "Awaiting approver"
            if rev.state == "in_review"
            else f"{len(g['blockers'])} item(s) block approval"
            if g["blockers"]
            else "Ready to submit"
        )
        s3 = st("engineer_review", "Engineer Review", state, detail)
    else:
        s3 = st("engineer_review", "Engineer Review", "pending", "Waiting for a draft MDS")
    if not approved:
        s4 = st(
            "vendor_compliance",
            "Vendor Compliance",
            "blocked" if rev else "pending",
            "Needs an approved MDS",
        )
    elif not offers:
        s4 = st("vendor_compliance", "Vendor Compliance", "active", "Upload vendor offers")
    else:
        s4 = st(
            "vendor_compliance",
            "Vendor Compliance",
            "completed" if len(runs) == len(offers) else "active",
            f"{len(runs)}/{len(offers)} offer(s) evaluated",
        )
    if tbe is None:
        s5 = st(
            "tbe",
            "TBE & Bid Outputs",
            "active" if runs else "pending",
            "Create the TBE" if runs else "Waiting for compliance results",
        )
    elif tbe.state == "approved":
        s5 = st("tbe", "TBE & Bid Outputs", "completed", "TBE approved")
    else:
        s5 = st(
            "tbe",
            "TBE & Bid Outputs",
            "active",
            f"{'Provisional ' if tbe.provisional else ''}{tbe.state}",
        )
    return {"stages": [s1, s2, s3, s4, s5]}


def _cur_run(db: Session, offer: VendorOffer) -> ComplianceRun | None:
    return db.scalar(
        select(ComplianceRun)
        .where(ComplianceRun.vendor_offer_id == offer.id, ComplianceRun.is_current.is_(True))
        .limit(1)
    )


def dashboard(db: Session) -> dict:
    pending = []
    for rev in db.scalars(select(MdsRevision).where(MdsRevision.state == "in_review")):
        mds_doc = db.get(MdsDocument, rev.mds_document_id)
        eq = db.get(Equipment, mds_doc.equipment_id)
        p = db.get(Project, eq.project_id)
        pending.append(
            {
                "revision_id": rev.id,
                "equipment_id": eq.id,
                "equipment_tag": eq.tag,
                "label": mds_service.revision_label(rev),
                "project_code": p.code,
                "kind": "mds",
            }
        )
    for ev in db.scalars(select(TbeEvaluation).where(TbeEvaluation.state == "submitted")):
        eq = db.get(Equipment, ev.equipment_id)
        p = db.get(Project, eq.project_id)
        pending.append(
            {
                "revision_id": ev.id,
                "equipment_id": eq.id,
                "equipment_tag": eq.tag,
                "label": "TBE",
                "project_code": p.code,
                "kind": "tbe",
            }
        )
    summary = []
    for run in db.scalars(select(ComplianceRun).where(ComplianceRun.is_current.is_(True))):
        offer = db.get(VendorOffer, run.vendor_offer_id)
        eq = db.get(Equipment, offer.equipment_id)
        vendor = db.get(Vendor, offer.vendor_id)
        counts = {"compliant": 0, "deviating": 0, "unclear": 0, "missing": 0}
        for r in db.scalars(select(ComplianceResult).where(ComplianceResult.run_id == run.id)):
            counts[r.effective_classification] += 1
        summary.append(
            {
                "vendor": vendor.name,
                "equipment_tag": eq.tag,
                "offer_id": offer.id,
                "equipment_id": eq.id,
                **counts,
            }
        )
    open_devs = db.scalar(
        select(func.count())
        .select_from(DeviationRecord)
        .join(ComplianceRun, ComplianceRun.id == DeviationRecord.run_id)
        .where(DeviationRecord.status == "open", ComplianceRun.is_current.is_(True))
    )
    recent = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(10))
    return {
        "active_projects": db.scalar(select(func.count()).select_from(Project)) or 0,
        "equipment_count": db.scalar(select(func.count()).select_from(Equipment)) or 0,
        "documents_processed": db.scalar(
            select(func.count()).select_from(Document).where(Document.status == "processed")
        )
        or 0,
        "pending_approvals": pending,
        "open_deviations": open_devs or 0,
        "compliance_summary": sorted(summary, key=lambda x: (x["equipment_tag"], x["vendor"])),
        "recent_activity": [ser.audit_entry(a) for a in recent],
    }
