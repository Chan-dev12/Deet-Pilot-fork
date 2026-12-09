"""Document upload, extraction jobs, persisted candidates and cross-document conflicts."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, domain, jobs, storage
from app.db import utcnow
from app.engines import extraction as extraction_engine
from app.engines import ingestion
from app.engines.types import (
    DocumentContent,
    ExtractedCandidate,
    ExtractionResult,
    NormalisedQuantity,
    SourceLocation,
)
from app.errors import conflict, not_found, unprocessable
from app.llm.factory import get_provider
from app.models import (
    Document,
    Equipment,
    ExtractedField,
    FieldConflict,
    Project,
    SourceReference,
    User,
    VendorExtractedField,
)
from app.settings import get_settings

ROLES = {"pds", "project_spec", "material_spec", "vendor_offer", "other"}
MEDIA = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}
LOW_CONFIDENCE = Decimal("0.80")


# ---------------------------------------------------------------------------------------------
# Upload / read / remove
# ---------------------------------------------------------------------------------------------


def store_upload(
    db: Session,
    user: User,
    project: Project,
    *,
    filename: str,
    data: bytes,
    role: str,
    equipment_id: str | None,
    vendor_offer_id: str | None = None,
) -> Document:
    if role not in ROLES:
        raise unprocessable(f"Unknown document role '{role}'.")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    if len(data) == 0:
        raise unprocessable("The file is empty.")
    if len(data) > max_bytes:
        raise unprocessable(f"The file is larger than {get_settings().max_upload_mb} MB.")
    try:
        kind = ingestion.detect_file_kind(data, filename)
    except ingestion.UnsupportedDocument as exc:
        raise unprocessable(str(exc)) from exc
    if equipment_id:
        eq = db.get(Equipment, equipment_id)
        if eq is None or eq.project_id != project.id:
            raise not_found("Equipment")
    key, digest = storage.put(data)
    doc = Document(
        project_id=project.id,
        equipment_id=equipment_id,
        vendor_offer_id=vendor_offer_id,
        role=role,
        filename=filename.replace("\\", "/").split("/")[-1][:255],
        media_type=MEDIA[kind],
        file_kind=kind,
        sha256=digest,
        size_bytes=len(data),
        storage_key=key,
        status="uploaded",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.flush()
    audit.record(
        db,
        user,
        "document.upload",
        "document",
        doc.id,
        project_id=project.id,
        after={"filename": doc.filename, "role": role, "sha256": digest, "size_bytes": len(data)},
    )
    return doc


def read_content(doc: Document) -> DocumentContent:
    return ingestion.read_document(storage.read(doc.storage_key), doc.file_kind)  # type: ignore[arg-type]


def remove(db: Session, user: User, doc: Document, reason: str) -> Document:
    if len(reason.strip()) < 5:
        raise unprocessable("A reason of at least 5 characters is required.")
    if doc.status == "deleted":
        raise conflict("The document is already removed.")
    before = {"status": doc.status}
    doc.status = "deleted"
    doc.removal_reason = reason.strip()
    for f in db.scalars(select(ExtractedField).where(ExtractedField.source_document_id == doc.id)):
        f.status = "superseded"
    db.flush()
    if doc.equipment_id and doc.role != "vendor_offer":
        refresh_conflicts(db, user, doc.equipment_id)
    audit.record(
        db,
        user,
        "document.remove",
        "document",
        doc.id,
        project_id=doc.project_id,
        before=before,
        after={"status": "deleted"},
        reason=reason,
    )
    return doc


def enqueue_extraction(db: Session, user: User, doc: Document):
    if doc.role == "vendor_offer":
        raise conflict("Vendor offers are extracted by running compliance.")
    if not doc.equipment_id:
        raise unprocessable("Assign the document to an equipment tag before extraction.")
    if doc.status == "deleted":
        raise conflict("The document was removed.")
    job = jobs.enqueue(
        db, "extract_document", "document", doc.id, project_id=doc.project_id, user=user
    )
    doc.status = "processing"
    audit.record(
        db,
        user,
        "document.extract",
        "document",
        doc.id,
        project_id=doc.project_id,
        after={"job_id": job.id},
    )
    return job


# ---------------------------------------------------------------------------------------------
# Extraction persistence
# ---------------------------------------------------------------------------------------------


def _source_ref(db: Session, doc: Document, cand: ExtractedCandidate) -> SourceReference:
    loc = cand.location
    ref = SourceReference(
        document_id=doc.id,
        kind=loc.kind,
        sheet=loc.sheet,
        cell=loc.cell,
        page=loc.page,
        bbox=[format(v, "f") for v in loc.bbox] if loc.bbox else None,
        table_index=loc.table_index,
        row_index=loc.row_index,
        col_index=loc.col_index,
        line_index=loc.line_index,
        label=loc.label(),
        quote=cand.quote,
    )
    db.add(ref)
    db.flush()
    return ref


def _field_kwargs(doc: Document, ref: SourceReference, cand: ExtractedCandidate, job_id) -> dict:
    norm = cand.normalisation
    flags = list(cand.flags)
    status = "needs_review" if (cand.confidence < LOW_CONFIDENCE or flags) else "extracted"
    return dict(
        field_key=cand.field_key,
        display_name=cand.display_name,
        original_value=cand.original_value,
        original_unit=cand.original_unit,
        normalised_value=norm.normalised_value if norm else None,
        normalised_unit=norm.normalised_unit if norm else None,
        pressure_basis=norm.pressure_basis if norm else None,
        text_value=cand.text_value,
        expression_multiplier=cand.expression_multiplier,
        label_text=cand.label_text,
        normalisation_status=norm.status if norm else "not_applicable",
        normalisation_note=norm.note if norm else None,
        conversion=norm.model_dump(mode="json") if norm else None,
        source_document_id=doc.id,
        source_reference_id=ref.id,
        source_location=ref.label,
        extraction_method=cand.extraction_method,
        confidence=cand.confidence,
        confidence_factors={k: format(v, "f") for k, v in cand.confidence_factors.items()},
        status=status,
        flags=flags,
        job_id=job_id,
    )


def persist_candidates(
    db: Session, doc: Document, result: ExtractionResult, job_id: str | None
) -> list[ExtractedField | VendorExtractedField]:
    model = VendorExtractedField if doc.role == "vendor_offer" else ExtractedField
    for old in db.scalars(
        select(model).where(model.source_document_id == doc.id, model.status != "superseded")
    ):
        old.status = "superseded"
    rows = []
    for cand in result.candidates:
        ref = _source_ref(db, doc, cand)
        kwargs = _field_kwargs(doc, ref, cand, job_id)
        if model is VendorExtractedField:
            row = VendorExtractedField(vendor_offer_id=doc.vendor_offer_id, **kwargs)
        else:
            row = ExtractedField(equipment_id=doc.equipment_id, **kwargs)
        db.add(row)
        rows.append(row)
    db.flush()
    return rows


def row_to_candidate(db: Session, row: ExtractedField | VendorExtractedField) -> ExtractedCandidate:
    ref = db.get(SourceReference, row.source_reference_id)
    loc = SourceLocation(
        kind=ref.kind,  # type: ignore[arg-type]
        sheet=ref.sheet,
        cell=ref.cell,
        page=ref.page,
        bbox=tuple(Decimal(v) for v in ref.bbox) if ref.bbox else None,  # type: ignore[arg-type]
        table_index=ref.table_index,
        row_index=ref.row_index,
        col_index=ref.col_index,
        line_index=ref.line_index,
    )
    norm = NormalisedQuantity.model_validate(row.conversion) if row.conversion else None
    return ExtractedCandidate(
        field_key=row.field_key,
        display_name=row.display_name,
        original_value=row.original_value,
        original_unit=row.original_unit,
        quote=ref.quote,
        label_text=row.label_text,
        location=loc,
        extraction_method=row.extraction_method,  # type: ignore[arg-type]
        normalisation=norm,
        text_value=row.text_value,
        expression_multiplier=row.expression_multiplier,
        confidence=row.confidence,
        confidence_factors={k: Decimal(str(v)) for k, v in (row.confidence_factors or {}).items()},
        flags=list(row.flags or []),
    )


def active_fields(db: Session, equipment_id: str) -> list[ExtractedField]:
    return list(
        db.scalars(
            select(ExtractedField)
            .join(Document, Document.id == ExtractedField.source_document_id)
            .where(
                ExtractedField.equipment_id == equipment_id,
                ExtractedField.status != "superseded",
                Document.status != "deleted",
            )
            .order_by(ExtractedField.created_at)
        )
    )


def refresh_conflicts(db: Session, user: User | None, equipment_id: str) -> list[FieldConflict]:
    """Recompute cross-document conflicts. Never resolves; resolved conflicts stay resolved while
    their candidate set is unchanged, otherwise they are reopened."""
    rows = active_fields(db, equipment_id)
    candidates = [row_to_candidate(db, r) for r in rows]
    groups = extraction_engine.detect_conflicts(candidates, domain.schema())
    existing = {
        c.field_key: c
        for c in db.scalars(select(FieldConflict).where(FieldConflict.equipment_id == equipment_id))
    }
    in_conflict: set[str] = set()
    seen_fields: set[str] = set()
    for g in groups:
        ids = sorted(rows[i].id for i in g.candidate_indexes)
        in_conflict.update(ids)
        seen_fields.add(g.field_key)
        cur = existing.get(g.field_key)
        if cur is None:
            cur = FieldConflict(
                equipment_id=equipment_id,
                field_key=g.field_key,
                candidate_ids=ids,
                summary=g.summary,
                status="open",
            )
            db.add(cur)
            db.flush()
            audit.record(
                db,
                user,
                "conflict.detected",
                "field_conflict",
                cur.id,
                after={"field_key": g.field_key, "summary": g.summary},
            )
        elif sorted(cur.candidate_ids) != ids:
            before = {"status": cur.status, "candidate_ids": cur.candidate_ids}
            cur.candidate_ids = ids
            cur.summary = g.summary
            if cur.status == "resolved":
                cur.status = "open"
                cur.chosen_extracted_field_id = None
                cur.resolution_reason = None
                cur.resolved_by = None
                cur.resolved_at = None
            audit.record(
                db,
                user,
                "conflict.updated",
                "field_conflict",
                cur.id,
                before=before,
                after={"status": cur.status, "candidate_ids": ids},
            )
    for key, cur in existing.items():
        if key not in seen_fields and cur.status == "open":
            cur.status = "resolved"
            cur.resolution_reason = "No longer conflicting (source documents changed)."
            cur.resolved_at = utcnow()
            audit.record(
                db, user, "conflict.cleared", "field_conflict", cur.id, after={"status": "resolved"}
            )
    for r in rows:
        r.conflict = r.id in in_conflict
    db.flush()
    return list(existing.values())


def resolve_conflict(
    db: Session, user: User, c: FieldConflict, chosen_id: str, reason: str
) -> FieldConflict:
    if c.status != "open":
        raise conflict("The conflict is not open.")
    if chosen_id not in c.candidate_ids:
        raise unprocessable("The chosen value is not one of the conflicting candidates.")
    if len(reason.strip()) < 5:
        raise unprocessable("A reason of at least 5 characters is required.")
    c.status = "resolved"
    c.chosen_extracted_field_id = chosen_id
    c.resolution_reason = reason.strip()
    c.resolved_by = user.id
    c.resolved_at = utcnow()
    audit.record(
        db,
        user,
        "conflict.resolve",
        "field_conflict",
        c.id,
        after={"chosen_extracted_field_id": chosen_id},
        reason=reason,
    )
    return c


# ---------------------------------------------------------------------------------------------
# Job
# ---------------------------------------------------------------------------------------------


def run_extraction(db: Session, doc: Document, job_id: str | None) -> ExtractionResult:
    content = read_content(doc)
    doc.page_count = content.page_count
    doc.scanned_pages = list(content.scanned_pages)
    project = db.get(Project, doc.project_id)
    result = extraction_engine.extract(
        content,
        domain.schema(),
        doc.role,  # type: ignore[arg-type]
        domain.unit_policy(project),
        get_provider(get_settings()),
        domain.config_dir(),
    )
    doc.warnings = list(content.warnings) + list(result.notes)
    persist_candidates(db, doc, result, job_id)
    return result


@jobs.register("extract_document")
def _extract_job(db: Session, job) -> dict:
    doc = db.get(Document, job.target_id)
    if doc is None:
        raise ValueError("document not found")
    try:
        result = run_extraction(db, doc, job.id)
        doc.status = "processed"
        refresh_conflicts(db, None, doc.equipment_id)
        audit.record(
            db,
            None,
            "document.extracted",
            "document",
            doc.id,
            project_id=doc.project_id,
            after={
                "candidates": len(result.candidates),
                "llm_used": result.llm_used,
                "missing_required": result.missing_required,
            },
        )
        db.commit()
        return {
            "candidates": len(result.candidates),
            "missing_required": result.missing_required,
            "llm_used": result.llm_used,
            "scanned_pages": doc.scanned_pages,
        }
    except Exception:
        db.rollback()
        doc = db.get(Document, job.target_id)
        doc.status = "failed"
        db.commit()
        raise
