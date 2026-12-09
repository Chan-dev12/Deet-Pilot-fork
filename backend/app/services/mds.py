"""MDS drafts, engineer review actions, validation, approval gate and revision lifecycle."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, domain
from app.db import utcnow
from app.engines import mds as mds_engine
from app.engines import rules as rules_engine
from app.engines import units
from app.engines.formatting import display_unit, format_display, plain
from app.engines.schema import FieldDef
from app.engines.types import FieldValue
from app.errors import conflict, forbidden, not_found, unprocessable
from app.models import (
    Approval,
    Document,
    EngineerReview,
    Equipment,
    ExtractedField,
    FieldConflict,
    MdsDocument,
    MdsFieldValue,
    MdsRevision,
    Project,
    User,
    ValidationResult,
)
from app.services.documents import LOW_CONFIDENCE, active_fields, row_to_candidate

OPEN_STATES = ("draft", "in_review")


def revision_label(rev: MdsRevision) -> str:
    if rev.state in ("approved", "superseded"):
        return f"Revision {rev.number} (Engineer Approved)"
    return f"Draft {rev.number}"


def get_or_create_document(db: Session, eq: Equipment) -> MdsDocument:
    doc = db.scalar(select(MdsDocument).where(MdsDocument.equipment_id == eq.id))
    if doc is None:
        doc = MdsDocument(project_id=eq.project_id, equipment_id=eq.id)
        db.add(doc)
        db.flush()
    return doc


def revisions(db: Session, mds_doc: MdsDocument) -> list[MdsRevision]:
    return list(
        db.scalars(
            select(MdsRevision)
            .where(MdsRevision.mds_document_id == mds_doc.id)
            .order_by(MdsRevision.number)
        )
    )


def latest_approved(db: Session, equipment_id: str) -> MdsRevision | None:
    return db.scalar(
        select(MdsRevision)
        .join(MdsDocument, MdsDocument.id == MdsRevision.mds_document_id)
        .where(MdsDocument.equipment_id == equipment_id, MdsRevision.state == "approved")
        .order_by(MdsRevision.number.desc())
        .limit(1)
    )


def equipment_of(db: Session, rev: MdsRevision) -> Equipment:
    mds_doc = db.get(MdsDocument, rev.mds_document_id)
    return db.get(Equipment, mds_doc.equipment_id)


def field_values(db: Session, rev: MdsRevision) -> list[MdsFieldValue]:
    return list(db.scalars(select(MdsFieldValue).where(MdsFieldValue.revision_id == rev.id)))


# ---------------------------------------------------------------------------------------------
# Populate a field value from an extracted field
# ---------------------------------------------------------------------------------------------


def _display(fdef: FieldDef, fv: MdsFieldValue) -> str | None:
    if fv.status == "not_applicable":
        return "N/A"
    if fdef.value_type == "quantity" and fv.normalised_value is not None:
        unit = display_unit(fv.normalised_unit, fv.pressure_basis)
        if fdef.unit_set == "DIMENSIONLESS":
            unit = None
        return format_display(fv.normalised_value, unit, fv.precision)
    if fv.text_value:
        return fv.text_value
    if fv.original_value:
        return " ".join(x for x in [fv.original_value, fv.original_unit] if x)
    return None


def _attention(fdef: FieldDef, ef: ExtractedField | None) -> list[str]:
    reasons = []
    if ef is not None:
        if ef.confidence < LOW_CONFIDENCE:
            reasons.append(f"Low confidence ({plain(ef.confidence)} < 0.80, DA-006)")
        for flag in ef.flags or []:
            if flag != "low_confidence":
                reasons.append(flag.replace("_", " ").capitalize())
        if ef.extraction_method in ("pattern_fallback", "llm_structured"):
            reasons.append(f"Extracted by {domain.method_label(ef.extraction_method)}")
    for code in domain.field_demo_assumptions(fdef.key):
        reasons.append(f"Demo assumption {code}")
    return reasons


def _apply_extracted(fv: MdsFieldValue, fdef: FieldDef, ef: ExtractedField) -> None:
    fv.original_value = ef.original_value
    fv.original_unit = ef.original_unit
    ok = ef.normalisation_status == "ok"
    fv.normalised_value = ef.normalised_value if ok else None
    fv.normalised_unit = ef.normalised_unit if ok else None
    fv.pressure_basis = ef.pressure_basis
    fv.text_value = ef.text_value
    fv.expression_multiplier = ef.expression_multiplier
    fv.precision = fdef.precision
    fv.source_extracted_field_id = ef.id
    fv.source_document_id = ef.source_document_id
    fv.source_location = ef.source_location
    fv.extraction_method = ef.extraction_method
    fv.confidence = ef.confidence
    fv.manual_reason = None
    fv.na_reason = None
    has_value = (
        (ok and ef.normalised_value is not None)
        if fdef.value_type == "quantity"
        else bool(ef.text_value or (fdef.value_type in ("text", "integer") and ef.original_value))
    )
    fv.status = "populated" if has_value else "missing"
    reasons = _attention(fdef, ef)
    if not has_value:
        reasons.append("Value could not be normalised – correct it or choose another source")
    fv.attention_reasons = reasons
    fv.reviewed = False
    fv.reviewed_by = None
    fv.reviewed_at = None
    fv.derivation = None
    fv.display_value = _display(fdef, fv)


def to_field_value(fv: MdsFieldValue) -> FieldValue:
    return FieldValue(
        field_key=fv.field_key,
        value_type=fv.value_type,
        normalised_value=fv.normalised_value,
        normalised_unit=fv.normalised_unit,
        pressure_basis=fv.pressure_basis,
        text_value=fv.text_value,
        expression_multiplier=fv.expression_multiplier,
        original_value=fv.original_value,
        original_unit=fv.original_unit,
        precision=fv.precision,
        display_value=fv.display_value,
    )


def requirement_values(db: Session, rev: MdsRevision) -> dict[str, FieldValue]:
    return {
        fv.field_key: to_field_value(fv) for fv in field_values(db, rev) if fv.status == "populated"
    }


# ---------------------------------------------------------------------------------------------
# Validation, derivations, hash, gate
# ---------------------------------------------------------------------------------------------


def _dec_text(value: Decimal | None) -> str | None:
    return plain(value) if value is not None else None


def _hash_payload(fv: MdsFieldValue) -> dict:
    """What the approver signs off: the value AND its provenance (P1/P5), so a change of source
    or of the verbatim original text changes content_sha256."""
    return {
        "field_key": fv.field_key,
        "status": fv.status,
        "normalised_value": _dec_text(fv.normalised_value),
        "normalised_unit": fv.normalised_unit,
        "pressure_basis": fv.pressure_basis,
        "text_value": fv.text_value,
        "expression_multiplier": _dec_text(fv.expression_multiplier),
        "precision": fv.precision,
        "display_value": fv.display_value,
        "original_value": fv.original_value,
        "original_unit": fv.original_unit,
        "extraction_method": fv.extraction_method,
        "source_extracted_field_id": fv.source_extracted_field_id,
        "source_document_id": fv.source_document_id,
        "source_location": fv.source_location,
        "manual_reason": fv.manual_reason,
        "na_reason": fv.na_reason,
    }


def recompute(db: Session, rev: MdsRevision) -> None:
    """Re-run validation rules and the content hash for a draft revision."""
    values = field_values(db, rev)
    for old in db.scalars(select(ValidationResult).where(ValidationResult.revision_id == rev.id)):
        db.delete(old)
    results = rules_engine.run_validation(
        {fv.field_key: to_field_value(fv) for fv in values if fv.status == "populated"},
        domain.schema(),
        domain.config_dir(),
    )
    for r in results:
        db.add(
            ValidationResult(
                revision_id=rev.id,
                rule_id=r.rule_id,
                rule_version=r.rule_version,
                field_keys=r.field_keys,
                outcome=r.outcome,
                severity=r.severity,
                message=r.message,
                expected=r.expected,
                actual=r.actual,
                approval_status=r.approval_status,
                reference=r.reference,
            )
        )
    rev.content_sha256 = mds_engine.content_sha256([_hash_payload(v) for v in values])
    db.flush()


def _propose_derivations(db: Session, rev: MdsRevision) -> None:
    values = field_values(db, rev)
    by_key = {v.field_key: v for v in values}
    proposals = rules_engine.propose_derivations(
        {v.field_key: to_field_value(v) for v in values if v.status == "populated"},
        domain.schema(),
        domain.config_dir(),
    )
    for p in proposals:
        fv = by_key.get(p.field_key)
        if fv is None:
            continue
        fv.derivation = {
            "rule_id": p.rule_id,
            "proposed_value": plain(p.proposed_value),
            "proposed_display": p.proposed_display,
            "precision": p.precision,
            "explanation": p.explanation,
            "assumption": p.assumption,
            "decision": "pending",
            "decided_by": None,
            "decided_at": None,
        }
    db.flush()


def gate(db: Session, rev: MdsRevision) -> dict:
    blockers: list[dict] = []
    for fv in field_values(db, rev):
        name = fv.display_name
        if fv.status == "conflict":
            blockers.append(
                {
                    "code": "CONFLICT_OPEN",
                    "field_key": fv.field_key,
                    "message": f"{name}: conflicting source values must be resolved",
                }
            )
        elif fv.required and fv.status == "missing":
            blockers.append(
                {
                    "code": "REQUIRED_MISSING",
                    "field_key": fv.field_key,
                    "message": f"{name}: required value is missing (enter it or mark N/A)",
                }
            )
        if fv.attention_reasons and not fv.reviewed and fv.status != "not_applicable":
            blockers.append(
                {
                    "code": "ATTENTION_NOT_REVIEWED",
                    "field_key": fv.field_key,
                    "message": f"{name}: flagged value not yet reviewed",
                }
            )
        if fv.derivation and fv.derivation.get("decision") == "pending":
            blockers.append(
                {
                    "code": "DERIVATION_PENDING",
                    "field_key": fv.field_key,
                    "message": f"{name}: accept or reject {fv.derivation['rule_id']}",
                }
            )
    for r in db.scalars(select(ValidationResult).where(ValidationResult.revision_id == rev.id)):
        if r.outcome == "fail" and r.severity == "error":
            blockers.append(
                {"code": "RULE_ERROR", "field_key": None, "message": f"{r.rule_id}: {r.message}"}
            )
    return {"ready": not blockers, "blockers": blockers}


# ---------------------------------------------------------------------------------------------
# Create draft / new draft
# ---------------------------------------------------------------------------------------------


def create_draft(db: Session, user: User, eq: Equipment) -> MdsRevision:
    mds_doc = get_or_create_document(db, eq)
    revs = revisions(db, mds_doc)
    if any(r.state in OPEN_STATES for r in revs):
        raise conflict("A draft or in-review revision already exists for this tag.")
    extracted = active_fields(db, eq.id)
    if not extracted:
        raise conflict("No extracted data yet. Upload and extract a PDS first.")
    schema = domain.schema()
    rev = MdsRevision(
        mds_document_id=mds_doc.id,
        number=(max((r.number for r in revs), default=0) + 1),
        state="draft",
        schema_version=schema.version,
        created_by=user.id,
    )
    db.add(rev)
    db.flush()
    conflicts = {
        c.field_key: c
        for c in db.scalars(select(FieldConflict).where(FieldConflict.equipment_id == eq.id))
    }
    by_field: dict[str, list[ExtractedField]] = {}
    for ef in extracted:
        by_field.setdefault(ef.field_key, []).append(ef)
    roles = {
        d.id: d.role for d in db.scalars(select(Document).where(Document.equipment_id == eq.id))
    }
    for fdef in schema.mds_fields():
        fv = MdsFieldValue(
            revision_id=rev.id,
            field_key=fdef.key,
            group_key=fdef.group,
            display_name=fdef.name,
            value_type=fdef.value_type,
            required=fdef.required,
            precision=fdef.precision,
            status="missing",
            attention_reasons=[],
            demo_assumptions=domain.field_demo_assumptions(fdef.key),
        )
        cands = by_field.get(fdef.key, [])
        c = conflicts.get(fdef.key)
        if c is not None and c.status == "open":
            fv.status = "conflict"
            fv.attention_reasons = [f"Conflict: {c.summary}"]
        elif cands:
            chosen: ExtractedField | None = None
            if c is not None and c.chosen_extracted_field_id:
                chosen = next((x for x in cands if x.id == c.chosen_extracted_field_id), None)
            if chosen is None:
                idx = mds_engine.choose_candidate(
                    [
                        (row_to_candidate(db, x), roles.get(x.source_document_id, "other"))
                        for x in cands
                    ]
                )
                chosen = cands[idx] if idx is not None else None
            if chosen is not None:
                _apply_extracted(fv, fdef, chosen)
        else:
            fv.attention_reasons = []
        fv.display_value = _display(fdef, fv)
        db.add(fv)
    db.flush()
    _propose_derivations(db, rev)
    recompute(db, rev)
    project_id = eq.project_id
    audit.record(
        db,
        user,
        "mds.draft_created",
        "mds_revision",
        rev.id,
        project_id=project_id,
        after={"number": rev.number, "content_sha256": rev.content_sha256},
    )
    return rev


def new_draft_from(db: Session, user: User, base: MdsRevision) -> MdsRevision:
    if base.state != "approved":
        raise conflict("A new draft can only be based on the current approved revision.")
    mds_doc = db.get(MdsDocument, base.mds_document_id)
    revs = revisions(db, mds_doc)
    if any(r.state in OPEN_STATES for r in revs):
        raise conflict("A draft or in-review revision already exists for this tag.")
    rev = MdsRevision(
        mds_document_id=mds_doc.id,
        number=max(r.number for r in revs) + 1,
        state="draft",
        schema_version=base.schema_version,
        template_key=base.template_key,
        based_on_revision_id=base.id,
        created_by=user.id,
    )
    db.add(rev)
    db.flush()
    skip = {"id", "revision_id", "created_at", "updated_at"}
    for fv in field_values(db, base):
        data = {c: getattr(fv, c) for c in audit.snapshot(fv) if c not in skip}
        db.add(MdsFieldValue(revision_id=rev.id, **data))
    db.flush()
    recompute(db, rev)
    audit.record(
        db,
        user,
        "mds.new_draft",
        "mds_revision",
        rev.id,
        project_id=mds_doc.project_id,
        after={"number": rev.number, "based_on": base.id},
    )
    return rev


# ---------------------------------------------------------------------------------------------
# Field actions (engineer review)
# ---------------------------------------------------------------------------------------------


# Columns captured before/after every engineer action (EngineerReview and audit). Includes the
# verbatim original text and the provenance so a later correction or choose_source never erases
# an earlier manual entry from history (P1/P5/P7).
_HISTORY_FIELDS = [
    "status",
    "display_value",
    "original_value",
    "original_unit",
    "normalised_value",
    "normalised_unit",
    "pressure_basis",
    "text_value",
    "expression_multiplier",
    "precision",
    "extraction_method",
    "source_extracted_field_id",
    "source_document_id",
    "source_location",
    "manual_reason",
    "na_reason",
    "reviewed",
    "derivation",
]


def _require_draft(rev: MdsRevision) -> None:
    if rev.state != "draft":
        raise conflict(f"{revision_label(rev)} is {rev.state}; only drafts can be edited.")


def field_action(
    db: Session, user: User, rev: MdsRevision, field_key: str, body: dict
) -> MdsFieldValue:
    _require_draft(rev)
    fv = db.scalar(
        select(MdsFieldValue).where(
            MdsFieldValue.revision_id == rev.id, MdsFieldValue.field_key == field_key
        )
    )
    if fv is None:
        raise not_found("Field")
    fdef = domain.schema().field(field_key)
    action = body.get("action")
    reason = (body.get("reason") or "").strip()
    before = audit.snapshot(fv, _HISTORY_FIELDS)
    now = utcnow()
    eq = equipment_of(db, rev)

    if action == "mark_reviewed":
        fv.reviewed, fv.reviewed_by, fv.reviewed_at = True, user.id, now
    elif action == "correct":
        _manual_entry(db, fv, fdef, eq, body, reason)
        fv.reviewed, fv.reviewed_by, fv.reviewed_at = True, user.id, now
    elif action == "mark_na":
        if len(reason) < 5:
            raise unprocessable("A reason of at least 5 characters is required.")
        fv.status, fv.na_reason = "not_applicable", reason
        fv.display_value = "N/A"
        fv.reviewed, fv.reviewed_by, fv.reviewed_at = True, user.id, now
    elif action in ("accept_derivation", "reject_derivation"):
        if not fv.derivation or fv.derivation.get("decision") != "pending":
            raise conflict("No pending derivation for this field.")
        d = dict(fv.derivation)
        d.update(
            decision="accepted" if action == "accept_derivation" else "rejected",
            decided_by=user.username,
            decided_at=now.isoformat(),
        )
        if action == "accept_derivation":
            fv.normalised_value = Decimal(d["proposed_value"])
            fv.precision = int(d["precision"])
            fv.display_value = d["proposed_display"]
            fv.reviewed, fv.reviewed_by, fv.reviewed_at = True, user.id, now
        fv.derivation = d
    elif action == "choose_source":
        ef = db.get(ExtractedField, body.get("extracted_field_id") or "")
        if ef is None or ef.field_key != field_key or ef.equipment_id != eq.id:
            raise unprocessable("Choose an extracted value of this field.")
        src_doc = db.get(Document, ef.source_document_id)
        if ef.status == "superseded" or src_doc is None or src_doc.status == "deleted":
            # Same filter as documents.active_fields: a re-extracted value or one from a removed
            # document is no longer a valid source (P1/P5).
            raise conflict(
                "This extracted value is no longer current (superseded or its document was "
                "removed). Choose a current value."
            )
        if len(reason) < 5:
            raise unprocessable("A reason of at least 5 characters is required.")
        c = db.scalar(
            select(FieldConflict).where(
                FieldConflict.equipment_id == eq.id, FieldConflict.field_key == field_key
            )
        )
        if c is not None and c.status == "open":
            from app.services.documents import resolve_conflict

            resolve_conflict(db, user, c, ef.id, reason)
        _apply_extracted(fv, fdef, ef)
        fv.reviewed, fv.reviewed_by, fv.reviewed_at = True, user.id, now
        db.flush()
        _propose_derivations(db, rev)
    else:
        raise unprocessable(f"Unknown action '{action}'.")

    fv.updated_at = now
    db.flush()
    recompute(db, rev)
    after = audit.snapshot(fv, list(before))
    db.add(
        EngineerReview(
            revision_id=rev.id,
            field_value_id=fv.id,
            field_key=field_key,
            action=action,
            before=before,
            after=after,
            reason=reason or None,
            user_id=user.id,
        )
    )
    audit.record(
        db,
        user,
        f"mds.field.{action}",
        "mds_field_value",
        fv.id,
        project_id=eq.project_id,
        before=before,
        after=after,
        reason=reason or None,
    )
    return fv


def _manual_entry(
    db: Session, fv: MdsFieldValue, fdef: FieldDef, eq: Equipment, body: dict, reason: str
) -> None:
    value = (body.get("value") or "").strip()
    unit = (body.get("unit") or "").strip() or None
    if not value:
        raise unprocessable("A value is required.")
    if len(reason) < 5:
        raise unprocessable("A reason of at least 5 characters is required.")
    fv.text_value = None
    fv.normalised_value = fv.normalised_unit = fv.pressure_basis = None
    fv.expression_multiplier = None
    if fdef.value_type == "quantity":
        project = db.get(Project, eq.project_id)
        nq = units.normalise_quantity(
            value, unit, fdef, domain.unit_policy(project), domain.config_dir()
        )
        if nq.status != "ok":
            raise unprocessable(f"The value cannot be normalised: {nq.note or nq.status}.")
        fv.normalised_value, fv.normalised_unit = nq.normalised_value, nq.normalised_unit
        fv.pressure_basis = nq.pressure_basis
    elif fdef.value_type == "designation":
        import re

        m = re.search(fdef.designation.pattern, value)
        if not m:
            raise unprocessable(f"'{value}' is not a recognised {fdef.name} designation.")
        code = m.group(1).upper() if fdef.designation.upper else m.group(1)
        fv.text_value = fdef.designation.format.format(code)
    elif fdef.value_type == "expression":
        import re

        m = re.search(fdef.expression.pattern, value)
        if not m:
            raise unprocessable("Enter the requirement as e.g. '1.5 × MAWP'.")
        fv.expression_multiplier = Decimal(m.group(1))
        fv.text_value = fdef.expression.format.format(m.group(1))
    else:
        fv.text_value = value
    fv.original_value, fv.original_unit = value, unit
    fv.source_extracted_field_id = fv.source_document_id = fv.source_location = None
    fv.extraction_method = "manual_entry"
    fv.confidence = None
    fv.manual_reason = reason
    fv.na_reason = None
    fv.status = "populated"
    fv.derivation = None
    fv.display_value = _display(fdef, fv)


# ---------------------------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------------------------


def _approval(db, user, rev, action, comment=None):
    db.add(
        Approval(
            entity_type="mds_revision",
            entity_id=rev.id,
            action=action,
            user_id=user.id,
            comment=comment,
            content_sha256=rev.content_sha256,
        )
    )


def submit(db: Session, user: User, rev: MdsRevision, comment: str | None) -> MdsRevision:
    _require_draft(rev)
    recompute(db, rev)
    g = gate(db, rev)
    if not g["ready"]:
        raise conflict("The revision is not ready for approval.", blockers=g["blockers"])
    rev.state, rev.submitted_by, rev.submitted_at = "in_review", user.id, utcnow()
    _approval(db, user, rev, "submit", comment)
    audit.record(
        db,
        user,
        "mds.submit",
        "mds_revision",
        rev.id,
        project_id=equipment_of(db, rev).project_id,
        after={"state": "in_review", "content_sha256": rev.content_sha256},
        reason=comment,
    )
    return rev


def approve(
    db: Session, user: User, rev: MdsRevision, sha: str, comment: str | None
) -> MdsRevision:
    if rev.state != "in_review":
        raise conflict("Only a revision in review can be approved.")
    if rev.submitted_by == user.id:
        raise forbidden("The approver must be a different person from the submitter.")
    if sha != rev.content_sha256:
        raise conflict("The revision changed since you loaded it. Reload and review again.")
    g = gate(db, rev)
    if not g["ready"]:
        raise conflict("The revision is not ready for approval.", blockers=g["blockers"])
    mds_doc = db.get(MdsDocument, rev.mds_document_id)
    for other in revisions(db, mds_doc):
        if other.id != rev.id and other.state == "approved":
            other.state = "superseded"
            audit.record(
                db,
                user,
                "mds.superseded",
                "mds_revision",
                other.id,
                project_id=mds_doc.project_id,
                after={"state": "superseded"},
            )
    rev.state, rev.approved_by, rev.approved_at = "approved", user.id, utcnow()
    _approval(db, user, rev, "approve", comment)
    audit.record(
        db,
        user,
        "mds.approve",
        "mds_revision",
        rev.id,
        project_id=mds_doc.project_id,
        after={"state": "approved", "content_sha256": rev.content_sha256},
        reason=comment,
    )
    return rev


def return_to_draft(db: Session, user: User, rev: MdsRevision, reason: str) -> MdsRevision:
    if rev.state != "in_review":
        raise conflict("Only a revision in review can be returned.")
    if len(reason.strip()) < 5:
        raise unprocessable("A reason of at least 5 characters is required.")
    rev.state = "draft"
    _approval(db, user, rev, "return", reason)
    audit.record(
        db,
        user,
        "mds.return",
        "mds_revision",
        rev.id,
        project_id=equipment_of(db, rev).project_id,
        after={"state": "draft"},
        reason=reason,
    )
    return rev


def discard(db: Session, user: User, rev: MdsRevision, reason: str) -> MdsRevision:
    _require_draft(rev)
    if len(reason.strip()) < 5:
        raise unprocessable("A reason of at least 5 characters is required.")
    rev.state, rev.discard_reason = "discarded", reason.strip()
    audit.record(
        db,
        user,
        "mds.discard",
        "mds_revision",
        rev.id,
        project_id=equipment_of(db, rev).project_id,
        after={"state": "discarded"},
        reason=reason,
    )
    return rev


def issue(db: Session, user: User, rev: MdsRevision) -> MdsRevision:
    if rev.state != "approved":
        raise conflict("Only an approved revision can be issued for enquiry.")
    if rev.issued_at is not None:
        raise conflict("This revision was already issued.")
    rev.issued_by, rev.issued_at = user.id, utcnow()
    _approval(db, user, rev, "issue")
    audit.record(
        db,
        user,
        "mds.issue",
        "mds_revision",
        rev.id,
        project_id=equipment_of(db, rev).project_id,
        after={"issued_at": rev.issued_at},
    )
    return rev


# ---------------------------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------------------------


def summary(db: Session, rev: MdsRevision) -> dict:
    from app.services.serialize import iso, username

    return {
        "id": rev.id,
        "number": rev.number,
        "label": revision_label(rev),
        "state": rev.state,
        "created_at": iso(rev.created_at),
        "approved_at": iso(rev.approved_at),
        "approved_by_name": username(db, rev.approved_by),
    }


def field_dict(db: Session, fv: MdsFieldValue) -> dict:
    from app.models import SourceReference
    from app.services.serialize import dec, source_ref, username

    src = None
    llm_model = None
    if fv.source_extracted_field_id:
        ef = db.get(ExtractedField, fv.source_extracted_field_id)
        if ef is not None:
            src = source_ref(db, db.get(SourceReference, ef.source_reference_id))
            llm_model = ef.llm_model
    rev = db.get(MdsRevision, fv.revision_id)
    eq = equipment_of(db, rev)
    n_cands = db.scalar(
        select(func.count())
        .select_from(ExtractedField)
        .where(
            ExtractedField.equipment_id == eq.id,
            ExtractedField.field_key == fv.field_key,
            ExtractedField.status != "superseded",
        )
    )
    deriv = dict(fv.derivation) if fv.derivation else None
    if deriv is not None:
        deriv["decided_by_name"] = deriv.get("decided_by")
    return {
        "id": fv.id,
        "field_key": fv.field_key,
        "display_name": fv.display_name,
        "group_key": fv.group_key,
        "value_type": fv.value_type,
        "required": fv.required,
        "original_value": fv.original_value,
        "original_unit": fv.original_unit,
        "normalised_value": dec(fv.normalised_value),
        "normalised_unit": fv.normalised_unit,
        "pressure_basis": fv.pressure_basis,
        "text_value": fv.text_value,
        "expression_multiplier": dec(fv.expression_multiplier),
        "precision": fv.precision,
        "display_value": fv.display_value,
        "status": fv.status,
        "source": src,
        "source_extracted_field_id": fv.source_extracted_field_id,
        "extraction_method": fv.extraction_method,
        "extraction_method_label": domain.method_label(fv.extraction_method, llm_model),
        "confidence": dec(fv.confidence),
        "attention_reasons": fv.attention_reasons or [],
        "reviewed": fv.reviewed,
        "reviewed_by_name": username(db, fv.reviewed_by),
        "na_reason": fv.na_reason,
        "manual_reason": fv.manual_reason,
        "derivation": deriv,
        "demo_assumptions": fv.demo_assumptions or [],
        "candidates_count": n_cands or 0,
    }


def revision_dict(db: Session, rev: MdsRevision) -> dict:
    from app.services.serialize import iso, username

    schema = domain.schema()
    values = {fv.field_key: fv for fv in field_values(db, rev)}
    groups = []
    for g in sorted(schema.groups, key=lambda g: g.order):
        fields = [
            field_dict(db, values[f.key])
            for f in schema.mds_fields()
            if f.group == g.key and f.key in values
        ]
        groups.append({"key": g.key, "name": g.name, "fields": fields})
    counts = {"populated": 0, "missing": 0, "not_applicable": 0, "conflict": 0, "attention": 0}
    for fv in values.values():
        counts[fv.status] = counts.get(fv.status, 0) + 1
        if fv.attention_reasons and not fv.reviewed:
            counts["attention"] += 1
    validation = [
        {
            "rule_id": r.rule_id,
            "severity": r.severity,
            "outcome": r.outcome,
            "message": r.message,
            "expected": r.expected,
            "actual": r.actual,
            "approval_status": r.approval_status,
            "reference": r.reference,
            "field_keys": r.field_keys,
        }
        for r in db.scalars(
            select(ValidationResult)
            .where(ValidationResult.revision_id == rev.id)
            .order_by(ValidationResult.rule_id)
        )
    ]
    return {
        **summary(db, rev),
        "content_sha256": rev.content_sha256,
        "schema_version": rev.schema_version,
        "schema_label": schema.label,
        "template_label": "DEMONSTRATION TEMPLATE – not an industry-approved standard",
        "submitted_by_name": username(db, rev.submitted_by),
        "submitted_at": iso(rev.submitted_at),
        "issued_at": iso(rev.issued_at),
        "equipment_id": equipment_of(db, rev).id,
        "groups": groups,
        "validation": validation,
        "gate": gate(db, rev),
        "counts": counts,
    }


def history(db: Session, rev: MdsRevision) -> list[dict]:
    from app.services.serialize import iso, username

    out = [
        {
            "at": iso(r.created_at),
            "user_name": username(db, r.user_id),
            "kind": "review",
            "action": r.action,
            "field_key": r.field_key,
            "reason": r.reason,
            "before": r.before,
            "after": r.after,
        }
        for r in db.scalars(select(EngineerReview).where(EngineerReview.revision_id == rev.id))
    ]
    out += [
        {
            "at": iso(a.created_at),
            "user_name": username(db, a.user_id),
            "kind": "approval",
            "action": a.action,
            "field_key": None,
            "reason": a.comment,
            "before": None,
            "after": {"content_sha256": a.content_sha256},
        }
        for a in db.scalars(
            select(Approval).where(
                Approval.entity_type == "mds_revision", Approval.entity_id == rev.id
            )
        )
    ]
    return sorted(out, key=lambda x: x["at"] or "")
