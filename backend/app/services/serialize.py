"""ORM -> API dict serializers (numbers as strings, see docs/architecture/api.md)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import domain
from app.models import (
    AuditLog,
    Document,
    Equipment,
    ExtractedField,
    ProcessingJob,
    Project,
    SourceReference,
    User,
    VendorExtractedField,
)


def dec(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def iso(value) -> str | None:
    return value.isoformat() if value is not None else None


def username(db: Session, user_id: str | None) -> str | None:
    if not user_id:
        return None
    user = db.get(User, user_id)
    return user.username if user else None


def user(u: User) -> dict:
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role}


def project(db: Session, p: Project) -> dict:
    eq = db.scalar(select(func.count()).select_from(Equipment).where(Equipment.project_id == p.id))
    docs = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.project_id == p.id, Document.status != "deleted")
    )
    return {
        "id": p.id,
        "code": p.code,
        "name": p.name,
        "client": p.client,
        "description": p.description,
        "settings": p.settings or {},
        "created_at": iso(p.created_at),
        "equipment_count": eq or 0,
        "document_count": docs or 0,
    }


def equipment(e: Equipment) -> dict:
    return {
        "id": e.id,
        "project_id": e.project_id,
        "tag": e.tag,
        "service": e.service,
        "equipment_type": e.equipment_type,
        "created_at": iso(e.created_at),
    }


def job(j: ProcessingJob | None) -> dict | None:
    if j is None:
        return None
    return {
        "id": j.id,
        "kind": j.kind,
        "status": j.status,
        "target_type": j.target_type,
        "target_id": j.target_id,
        "error": j.error,
        "result": j.result or {},
        "created_at": iso(j.created_at),
        "started_at": iso(j.started_at),
        "finished_at": iso(j.finished_at),
    }


def latest_job(db: Session, target_id: str) -> ProcessingJob | None:
    return db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.target_id == target_id)
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
    )


def document(db: Session, d: Document) -> dict:
    return {
        "id": d.id,
        "project_id": d.project_id,
        "equipment_id": d.equipment_id,
        "vendor_offer_id": d.vendor_offer_id,
        "role": d.role,
        "filename": d.filename,
        "media_type": d.media_type,
        "file_kind": d.file_kind,
        "sha256": d.sha256,
        "size_bytes": d.size_bytes,
        "status": d.status,
        "page_count": d.page_count,
        "scanned_pages": d.scanned_pages or [],
        "warnings": d.warnings or [],
        "uploaded_by_name": username(db, d.uploaded_by),
        "removal_reason": d.removal_reason,
        "created_at": iso(d.created_at),
        "latest_job": job(latest_job(db, d.id)),
    }


def source_ref(db: Session, s: SourceReference | None) -> dict | None:
    if s is None:
        return None
    doc = db.get(Document, s.document_id)
    return {
        "id": s.id,
        "document_id": s.document_id,
        "document_name": doc.filename if doc else None,
        "kind": s.kind,
        "sheet": s.sheet,
        "cell": s.cell,
        "page": s.page,
        "bbox": s.bbox,
        "row_index": s.row_index,
        "col_index": s.col_index,
        "line_index": s.line_index,
        "table_index": s.table_index,
        "label": s.label,
        "quote": s.quote,
    }


def extracted_field(
    db: Session, f: ExtractedField | VendorExtractedField, llm_model: str | None = None
) -> dict:
    """``llm_model`` is accepted for backward compatibility and ignored: the label uses the model
    stored on the row at extraction time, never the one configured or reachable now (P11)."""
    del llm_model
    schema = domain.schema().by_key()
    fdef = schema.get(f.field_key)
    return {
        "id": f.id,
        "field_key": f.field_key,
        "display_name": f.display_name,
        "group_key": fdef.group if fdef else None,
        "original_value": f.original_value,
        "original_unit": f.original_unit,
        "normalised_value": dec(f.normalised_value),
        "normalised_unit": f.normalised_unit,
        "pressure_basis": f.pressure_basis,
        "text_value": f.text_value,
        "expression_multiplier": dec(f.expression_multiplier),
        "normalisation_status": f.normalisation_status,
        "normalisation_note": f.normalisation_note,
        "conversion": (f.conversion or {}).get("conversion") if f.conversion else None,
        "source_document_id": f.source_document_id,
        "source_location": f.source_location,
        "source": source_ref(db, db.get(SourceReference, f.source_reference_id)),
        "extraction_method": f.extraction_method,
        "extraction_method_label": domain.method_label(f.extraction_method, f.llm_model),
        "confidence": dec(f.confidence),
        "confidence_factors": f.confidence_factors or {},
        "status": f.status,
        "conflict": f.conflict,
        "flags": f.flags or [],
    }


def audit_entry(a: AuditLog) -> dict[str, Any]:
    return {
        "id": a.id,
        "at": iso(a.at),
        "actor_name": a.actor_name,
        "action": a.action,
        "entity_type": a.entity_type,
        "entity_id": a.entity_id,
        "project_id": a.project_id,
        "before": a.before,
        "after": a.after,
        "reason": a.reason,
    }
