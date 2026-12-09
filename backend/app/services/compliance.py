"""Vendor offers, compliance runs, review (confirm / override), clarifications, deviations."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, domain, jobs
from app.db import utcnow
from app.engines import clarifications as clar_engine
from app.engines import compliance as compliance_engine
from app.engines.types import CheckOutcome, Evidence, ItemOutcome, SourceLocation
from app.errors import conflict, not_found, unprocessable
from app.llm.factory import NO_AI_LABEL, get_provider
from app.models import (
    ClarificationQuestion,
    ComplianceCheck,
    ComplianceOverride,
    ComplianceResult,
    ComplianceRun,
    DeviationRecord,
    Document,
    Equipment,
    MdsRevision,
    Project,
    User,
    Vendor,
    VendorExtractedField,
    VendorOffer,
)
from app.services import documents as doc_service
from app.services import mds as mds_service
from app.settings import get_settings

CLASSES = ("compliant", "deviating", "unclear", "missing")
SEVERITIES = ("minor", "major", "critical")


# ---------------------------------------------------------------------------------------------
# Offers
# ---------------------------------------------------------------------------------------------


def get_or_create_vendor(db: Session, user: User, project_id: str, name: str) -> Vendor:
    name = name.strip()
    if not name:
        raise unprocessable("Vendor name is required.")
    v = db.scalar(select(Vendor).where(Vendor.project_id == project_id, Vendor.name == name))
    if v is None:
        v = Vendor(project_id=project_id, name=name)
        db.add(v)
        db.flush()
        audit.record(
            db, user, "vendor.create", "vendor", v.id, project_id=project_id, after={"name": name}
        )
    return v


def create_offer(
    db: Session,
    user: User,
    eq: Equipment,
    vendor_name: str,
    reference: str | None,
    filename: str,
    data: bytes,
) -> VendorOffer:
    rev = mds_service.latest_approved(db, eq.id)
    if rev is None:
        raise conflict("Vendor offers need an engineer-approved MDS revision for this tag.")
    project = db.get(Project, eq.project_id)
    vendor = get_or_create_vendor(db, user, eq.project_id, vendor_name)
    offer = VendorOffer(
        project_id=eq.project_id,
        equipment_id=eq.id,
        vendor_id=vendor.id,
        mds_revision_id=rev.id,
        reference=(reference or "").strip() or None,
        created_by=user.id,
    )
    db.add(offer)
    db.flush()
    doc_service.store_upload(
        db,
        user,
        project,
        filename=filename,
        data=data,
        role="vendor_offer",
        equipment_id=eq.id,
        vendor_offer_id=offer.id,
    )
    audit.record(
        db,
        user,
        "offer.create",
        "vendor_offer",
        offer.id,
        project_id=eq.project_id,
        after={"vendor": vendor.name, "mds_revision_id": rev.id},
    )
    return offer


def offer_document(db: Session, offer: VendorOffer) -> Document | None:
    return db.scalar(
        select(Document)
        .where(Document.vendor_offer_id == offer.id, Document.status != "deleted")
        .order_by(Document.created_at.desc())
        .limit(1)
    )


def current_run(db: Session, offer: VendorOffer) -> ComplianceRun | None:
    return db.scalar(
        select(ComplianceRun)
        .where(ComplianceRun.vendor_offer_id == offer.id, ComplianceRun.is_current.is_(True))
        .order_by(ComplianceRun.created_at.desc())
        .limit(1)
    )


def enqueue_run(db: Session, user: User, offer: VendorOffer):
    doc = offer_document(db, offer)
    if doc is None:
        raise conflict("The offer has no document.")
    job = jobs.enqueue(
        db, "compliance_run", "vendor_offer", offer.id, project_id=offer.project_id, user=user
    )
    # P7: the request itself is audited in the same transaction as the job row, so it is on
    # record even when the background job later fails or never runs.
    audit.record(
        db,
        user,
        "compliance.run_requested",
        "vendor_offer",
        offer.id,
        project_id=offer.project_id,
        after={
            "job_id": job.id,
            "document_id": doc.id,
            "mds_revision_id": offer.mds_revision_id,
        },
    )
    return job


# ---------------------------------------------------------------------------------------------
# Run (job)
# ---------------------------------------------------------------------------------------------


def _ev_dict(e: Evidence) -> dict:
    d = e.model_dump(mode="json")
    d["label"] = e.location.label()
    return d


def execute_run(
    db: Session, offer: VendorOffer, job_id: str | None, user: User | None
) -> ComplianceRun:
    doc = offer_document(db, offer)
    rev = db.get(MdsRevision, offer.mds_revision_id)
    if rev is None or rev.state not in ("approved", "superseded"):
        raise ValueError("offer is not pinned to an approved MDS revision")
    result = doc_service.run_extraction(db, doc, job_id)
    doc.status = "processed"
    vendor_rows = list(
        db.scalars(
            select(VendorExtractedField).where(
                VendorExtractedField.vendor_offer_id == offer.id,
                VendorExtractedField.status != "superseded",
            )
        )
    )
    candidates = [doc_service.row_to_candidate(db, r) for r in vendor_rows]
    content = doc_service.read_content(doc)
    provider = get_provider(get_settings())
    outcomes = compliance_engine.evaluate_offer(
        mds_service.requirement_values(db, rev),
        candidates,
        content,
        doc.filename,
        domain.schema(),
        domain.config_dir(),
        provider,
    )
    for old in db.scalars(
        select(ComplianceRun).where(
            ComplianceRun.vendor_offer_id == offer.id, ComplianceRun.is_current.is_(True)
        )
    ):
        old.is_current = False
    run = ComplianceRun(
        vendor_offer_id=offer.id,
        mds_revision_id=rev.id,
        status="completed",
        llm_mode="ai" if provider else "no_ai",
        llm_model=(getattr(provider, "model", None) or None) if provider else None,
        job_id=job_id,
        created_by=user.id if user else None,
        finished_at=utcnow(),
    )
    db.add(run)
    db.flush()
    requirements = mds_service.requirement_values(db, rev)
    for item in outcomes:
        _store_item(db, run, offer, item, requirements)
    offer.status = "evaluated"
    audit.record(
        db,
        user,
        "compliance.run",
        "compliance_run",
        run.id,
        project_id=offer.project_id,
        after={
            "offer_id": offer.id,
            "llm_mode": run.llm_mode,
            "llm_model": run.llm_model,
            "results": {o.item_key: o.classification for o in outcomes},
            "extracted": len(result.candidates),
        },
    )
    db.flush()
    return run


def _store_item(db, run, offer, item: ItemOutcome, requirements) -> ComplianceResult:
    res = ComplianceResult(
        run_id=run.id,
        item_key=item.item_key,
        title=item.title,
        order=item.order,
        system_classification=item.classification,
        effective_classification=item.classification,
        required_display=item.required_display,
        offered_display=item.offered_display,
        explanation=item.explanation,
        rule_text=item.rule_text,
        evidence=[_ev_dict(e) for e in item.evidence],
        method=item.method,
        proposed_severity=item.proposed_severity,
    )
    db.add(res)
    db.flush()
    for c in item.checks:
        db.add(
            ComplianceCheck(
                result_id=res.id,
                check_id=c.check_id,
                field_key=c.field_key,
                classification=c.classification,
                required_display=c.required_display,
                offered_display=c.offered_display,
                explanation=c.explanation,
                method=c.method,
                evidence=[_ev_dict(e) for e in c.evidence],
                details={**c.details, "rule_text": c.rule_text},
            )
        )
    clar = clar_engine.generate(item, requirements, domain.config_dir())
    db.add(
        ClarificationQuestion(
            run_id=run.id,
            result_id=res.id,
            item_key=item.item_key,
            template_id=clar.template_id,
            text=clar.text,
            needed=clar.needed,
        )
    )
    if item.classification == "deviating":
        _open_deviation(
            db, run, offer, res, item.proposed_severity or _default_severity(item.item_key)
        )
    return res


def _default_severity(item_key: str) -> str:
    """Proposed severity for an item from config/compliance/items.yaml (DA-009)."""
    data = domain.load_yaml("compliance/items.yaml")
    for it in data.get("items", []) if isinstance(data, dict) else []:
        if it.get("key") == item_key or it.get("item_key") == item_key:
            sev = it.get("proposed_severity") or it.get("severity")
            if isinstance(sev, dict):
                sev = sev.get("value")
            if sev in SEVERITIES:
                return sev
    raise ValueError(f"no proposed severity configured for item {item_key}")


def _next_number(db: Session, offer: VendorOffer) -> str:
    eq_offers = [
        o.id
        for o in db.scalars(
            select(VendorOffer).where(VendorOffer.equipment_id == offer.equipment_id)
        )
    ]
    n = len(
        list(
            db.scalars(
                select(DeviationRecord.id).where(DeviationRecord.vendor_offer_id.in_(eq_offers))
            )
        )
    )
    return f"DEV-{n + 1:03d}"


def _open_deviation(db, run, offer, res: ComplianceResult, severity: str) -> DeviationRecord:
    dev = DeviationRecord(
        run_id=run.id,
        result_id=res.id,
        vendor_offer_id=offer.id,
        item_key=res.item_key,
        title=res.title,
        required_display=res.required_display,
        offered_display=res.offered_display,
        description=res.explanation,
        proposed_severity=severity,
        severity=severity,
        severity_confirmed=False,
        status="open",
        engineer_comment=None,
    )
    db.add(dev)
    db.flush()
    return dev


@jobs.register("compliance_run")
def _run_job(db: Session, job) -> dict:
    offer = db.get(VendorOffer, job.target_id)
    user = db.get(User, job.created_by) if job.created_by else None
    run = execute_run(db, offer, job.id, user)
    db.commit()
    return {"run_id": run.id}


# ---------------------------------------------------------------------------------------------
# Review: confirm / override
# ---------------------------------------------------------------------------------------------


def _result_ctx(db: Session, res: ComplianceResult):
    run = db.get(ComplianceRun, res.run_id)
    offer = db.get(VendorOffer, run.vendor_offer_id)
    return run, offer


def _ensure_current(run: ComplianceRun) -> None:
    if not run.is_current:
        raise conflict("This result belongs to an older compliance run.")


def confirm(db: Session, user: User, res: ComplianceResult) -> ComplianceResult:
    run, offer = _result_ctx(db, res)
    _ensure_current(run)
    if res.review_state != "unreviewed":
        raise conflict("The result is already reviewed.")
    res.review_state, res.reviewed_by, res.reviewed_at = "confirmed", user.id, utcnow()
    audit.record(
        db,
        user,
        "compliance.confirm",
        "compliance_result",
        res.id,
        project_id=offer.project_id,
        after={"classification": res.effective_classification},
    )
    return res


def _rebuild_outcome(db: Session, res: ComplianceResult, classification: str) -> ItemOutcome:
    checks = []
    for c in db.scalars(select(ComplianceCheck).where(ComplianceCheck.result_id == res.id)):
        details = {k: str(v) for k, v in (c.details or {}).items() if k != "rule_text"}
        checks.append(
            CheckOutcome(
                check_id=c.check_id,
                field_key=c.field_key,
                classification=c.classification,
                required_display=c.required_display,
                offered_display=c.offered_display,
                explanation=c.explanation,
                rule_text=(c.details or {}).get("rule_text", ""),
                method=c.method,
                evidence=[_ev_from(e) for e in c.evidence],
                details=details,
            )
        )
    return ItemOutcome(
        item_key=res.item_key,
        title=res.title,
        order=res.order,
        classification=classification,
        required_display=res.required_display,
        offered_display=res.offered_display,
        explanation=res.explanation,
        rule_text=res.rule_text,
        method=res.method,
        checks=checks,
        evidence=[_ev_from(e) for e in res.evidence],
        proposed_severity=res.proposed_severity,
    )


def _ev_from(d: dict) -> Evidence:
    return Evidence(
        quote=d["quote"],
        location=SourceLocation.model_validate(d["location"]),
        document_name=d.get("document_name"),
    )


def override(
    db: Session, user: User, res: ComplianceResult, classification: str, reason: str
) -> ComplianceResult:
    run, offer = _result_ctx(db, res)
    _ensure_current(run)
    if classification not in CLASSES:
        raise unprocessable("Unknown classification.")
    if len(reason.strip()) < 10:
        raise unprocessable("An override needs a reason of at least 10 characters.")
    if classification == res.effective_classification:
        raise conflict("The result already has this classification.")
    dev = db.scalar(select(DeviationRecord).where(DeviationRecord.result_id == res.id))
    before = {
        "classification": res.effective_classification,
        "review_state": res.review_state,
        "deviation": _dev_state(dev),
    }
    db.add(
        ComplianceOverride(
            result_id=res.id,
            from_classification=res.effective_classification,
            to_classification=classification,
            reason=reason.strip(),
            user_id=user.id,
        )
    )
    res.effective_classification = classification
    res.review_state, res.reviewed_by, res.reviewed_at = "overridden", user.id, utcnow()
    if classification == "deviating":
        if dev is None:
            sev = res.proposed_severity or _default_severity(res.item_key)
            dev = _open_deviation(db, run, offer, res, sev)
            audit.record(
                db,
                user,
                "deviation.open",
                "deviation_record",
                dev.id,
                project_id=offer.project_id,
                after={
                    **_dev_state(dev),
                    "result_id": res.id,
                    "item_key": dev.item_key,
                    "proposed_severity": dev.proposed_severity,
                    "cause": "compliance.override",
                },
                reason=reason.strip(),
            )
        elif dev.status == "withdrawn":
            dev.status = "open"
    elif dev is not None and dev.status == "open":
        dev.status = "withdrawn"
        dev.engineer_comment = f"Withdrawn by override: {reason.strip()}"
    rev = db.get(MdsRevision, run.mds_revision_id)
    clar = clar_engine.generate(
        _rebuild_outcome(db, res, classification),
        mds_service.requirement_values(db, rev),
        domain.config_dir(),
    )
    q = db.scalar(select(ClarificationQuestion).where(ClarificationQuestion.result_id == res.id))
    if q is not None:
        q.text, q.template_id, q.needed = clar.text, clar.template_id, clar.needed
    audit.record(
        db,
        user,
        "compliance.override",
        "compliance_result",
        res.id,
        project_id=offer.project_id,
        before=before,
        after={
            "classification": classification,
            "review_state": res.review_state,
            "deviation": _dev_state(dev),
        },
        reason=reason,
    )
    return res


def _dev_state(dev: DeviationRecord | None) -> dict | None:
    """Deviation id/status for override audit before/after (P7)."""
    if dev is None:
        return None
    return {"id": dev.id, "status": dev.status, "severity": dev.severity}


def confirm_severity(
    db: Session, user: User, dev: DeviationRecord, severity: str, comment: str | None
) -> DeviationRecord:
    if severity not in SEVERITIES:
        raise unprocessable("Severity must be minor, major or critical.")
    if dev.status != "open":
        raise conflict("Only open deviations can be confirmed.")
    run = db.get(ComplianceRun, dev.run_id)
    _ensure_current(run)
    before = {"severity": dev.severity, "severity_confirmed": dev.severity_confirmed}
    dev.severity, dev.severity_confirmed = severity, True
    dev.confirmed_by, dev.confirmed_at = user.id, utcnow()
    if comment:
        dev.engineer_comment = comment.strip()
    offer = db.get(VendorOffer, dev.vendor_offer_id)
    audit.record(
        db,
        user,
        "deviation.confirm_severity",
        "deviation_record",
        dev.id,
        project_id=offer.project_id,
        before=before,
        after={"severity": severity, "severity_confirmed": True},
        reason=comment,
    )
    return dev


def set_clarification_status(
    db: Session, user: User, q: ClarificationQuestion, status: str
) -> ClarificationQuestion:
    if status not in ("draft", "issued", "closed"):
        raise unprocessable("Status must be draft, issued or closed.")
    before = {"status": q.status}
    q.status = status
    run = db.get(ComplianceRun, q.run_id)
    offer = db.get(VendorOffer, run.vendor_offer_id)
    audit.record(
        db,
        user,
        "clarification.status",
        "clarification_question",
        q.id,
        project_id=offer.project_id,
        before=before,
        after={"status": status},
    )
    return q


# ---------------------------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------------------------


def deviation_dict(db: Session, d: DeviationRecord) -> dict:
    from app.services.serialize import username

    offer = db.get(VendorOffer, d.vendor_offer_id)
    vendor = db.get(Vendor, offer.vendor_id)
    return {
        "id": d.id,
        "number": _dev_number(db, d),
        "vendor_name": vendor.name,
        "offer_id": offer.id,
        "item_key": d.item_key,
        "title": d.title,
        "required_display": d.required_display,
        "offered_display": d.offered_display,
        "description": d.description,
        "proposed_severity": d.proposed_severity,
        "severity": d.severity,
        "severity_confirmed": d.severity_confirmed,
        "confirmed_by_name": username(db, d.confirmed_by),
        "status": d.status,
        "engineer_comment": d.engineer_comment,
    }


def _dev_number(db: Session, d: DeviationRecord) -> str:
    offer = db.get(VendorOffer, d.vendor_offer_id)
    offers = [
        o.id
        for o in db.scalars(
            select(VendorOffer).where(VendorOffer.equipment_id == offer.equipment_id)
        )
    ]
    ids = list(
        db.scalars(
            select(DeviationRecord.id)
            .where(DeviationRecord.vendor_offer_id.in_(offers))
            .order_by(DeviationRecord.created_at, DeviationRecord.id)
        )
    )
    return f"DEV-{ids.index(d.id) + 1:03d}"


def result_dict(db: Session, res: ComplianceResult) -> dict:
    from app.services.serialize import username

    q = db.scalar(select(ClarificationQuestion).where(ClarificationQuestion.result_id == res.id))
    dev = db.scalar(select(DeviationRecord).where(DeviationRecord.result_id == res.id))
    ov = db.scalar(
        select(ComplianceOverride)
        .where(ComplianceOverride.result_id == res.id)
        .order_by(ComplianceOverride.created_at.desc())
        .limit(1)
    )
    checks = [
        {
            "check_id": c.check_id,
            "field_key": c.field_key,
            "classification": c.classification,
            "required_display": c.required_display,
            "offered_display": c.offered_display,
            "explanation": c.explanation,
            "method": c.method,
            "evidence": c.evidence,
            "details": c.details,
        }
        for c in db.scalars(select(ComplianceCheck).where(ComplianceCheck.result_id == res.id))
    ]
    return {
        "id": res.id,
        "item_key": res.item_key,
        "title": res.title,
        "order": res.order,
        "system_classification": res.system_classification,
        "effective_classification": res.effective_classification,
        "required_display": res.required_display,
        "offered_display": res.offered_display,
        "explanation": res.explanation,
        "rule_text": res.rule_text,
        "evidence": res.evidence,
        "method": res.method,
        "review_state": res.review_state,
        "reviewed_by_name": username(db, res.reviewed_by),
        "override_reason": ov.reason if (ov and res.review_state == "overridden") else None,
        "proposed_severity": res.proposed_severity,
        "checks": checks,
        "clarification": (
            {"id": q.id, "text": q.text, "needed": q.needed, "status": q.status} if q else None
        ),
        "deviation": deviation_dict(db, dev) if dev else None,
    }


def _counts(results: list[ComplianceResult]) -> dict:
    counts = dict.fromkeys(CLASSES, 0)
    for r in results:
        counts[r.effective_classification] += 1
    return counts


def analysis_label(run: ComplianceRun) -> str:
    """Label from what the run stored, never from the LLM status now (P11): an AI run stays an AI
    run when the server is offline later, and shows the model that actually ran. No probe."""
    if run.llm_mode == "ai":
        return f"Local AI ({run.llm_model})" if run.llm_model else "Local AI"
    return NO_AI_LABEL


def run_summary(db: Session, run: ComplianceRun) -> dict:
    from app.services.serialize import iso

    results = list(db.scalars(select(ComplianceResult).where(ComplianceResult.run_id == run.id)))
    return {
        "id": run.id,
        "status": run.status,
        "llm_mode": run.llm_mode,
        "analysis_label": analysis_label(run),
        "created_at": iso(run.created_at),
        "counts": _counts(results),
    }


def run_dict(db: Session, run: ComplianceRun) -> dict:
    offer = db.get(VendorOffer, run.vendor_offer_id)
    vendor = db.get(Vendor, offer.vendor_id)
    rev = db.get(MdsRevision, run.mds_revision_id)
    results = list(
        db.scalars(
            select(ComplianceResult)
            .where(ComplianceResult.run_id == run.id)
            .order_by(ComplianceResult.order)
        )
    )
    schema = domain.schema().by_key()
    nc = compliance_engine.not_checked_fields(domain.schema(), domain.config_dir())
    return {
        **run_summary(db, run),
        "vendor_name": vendor.name,
        "offer_id": offer.id,
        "is_current": run.is_current,
        "mds_revision_label": mds_service.revision_label(rev),
        "results": [result_dict(db, r) for r in results],
        "not_checked": [
            {"field_key": k, "display_name": schema[k].name} for k in nc if k in schema
        ],
    }


def offer_dict(db: Session, offer: VendorOffer) -> dict:
    from app.services.serialize import document, iso

    vendor = db.get(Vendor, offer.vendor_id)
    rev = db.get(MdsRevision, offer.mds_revision_id)
    doc = offer_document(db, offer)
    run = current_run(db, offer)
    return {
        "id": offer.id,
        "vendor_id": vendor.id,
        "vendor_name": vendor.name,
        "reference": offer.reference,
        "status": offer.status,
        "mds_revision_id": rev.id,
        "mds_revision_label": mds_service.revision_label(rev),
        "created_at": iso(offer.created_at),
        "document": document(db, doc) if doc else None,
        "current_run": run_summary(db, run) if run else None,
    }


def get_offer(db: Session, oid: str) -> VendorOffer:
    o = db.get(VendorOffer, oid)
    if o is None:
        raise not_found("Offer")
    return o


def equipment_runs(db: Session, equipment_id: str) -> list[tuple[VendorOffer, ComplianceRun]]:
    out = []
    for offer in db.scalars(
        select(VendorOffer)
        .where(VendorOffer.equipment_id == equipment_id)
        .order_by(VendorOffer.created_at)
    ):
        run = current_run(db, offer)
        if run is not None:
            out.append((offer, run))
    return out
