"""Build export DTOs from the database, call the writers, record the export (audited)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, domain, exports, storage
from app.db import utcnow
from app.exports.types import (
    ClarificationExportRow,
    ComplianceExportInput,
    ComplianceExportRow,
    DeviationExportRow,
    ExportHeader,
    MdsExportField,
    MdsExportInput,
    RegisterExportInput,
    TbeExportInput,
    TbeVendorColumn,
)
from app.models import (
    ClarificationQuestion,
    ComplianceResult,
    ComplianceRun,
    DeviationRecord,
    Document,
    Equipment,
    Export,
    MdsRevision,
    Project,
    TbeEvaluation,
    User,
    ValidationResult,
)
from app.services import compliance as comp
from app.services import mds as mds_service
from app.services import tbe as tbe_service
from app.services.serialize import username

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF = "application/pdf"
STATUS_LABELS = {
    "populated": "Populated",
    "missing": "Missing",
    "not_applicable": "Not applicable",
    "conflict": "Conflict",
}


def _header(db: Session, eq: Equipment, user: User) -> ExportHeader:
    p = db.get(Project, eq.project_id)
    return ExportHeader(
        project_code=p.code,
        project_name=p.name,
        equipment_tag=eq.tag,
        service=eq.service,
        generated_at=utcnow().isoformat(timespec="seconds"),
        generated_by=user.username,
    )


def _save(
    db: Session,
    user: User,
    entity_type: str,
    entity_id: str,
    kind: str,
    filename: str,
    data: bytes,
    watermarked: bool,
    project_id: str,
) -> None:
    key, digest = storage.put(data)
    exp = Export(
        entity_type=entity_type,
        entity_id=entity_id,
        kind=kind,
        filename=filename,
        sha256=digest,
        storage_key=key,
        watermarked=watermarked,
        created_by=user.id,
    )
    db.add(exp)
    db.flush()
    audit.record(
        db,
        user,
        "export.create",
        entity_type,
        entity_id,
        project_id=project_id,
        after={"kind": kind, "filename": filename, "sha256": digest, "watermarked": watermarked},
    )


def mds_export(db: Session, user: User, rev: MdsRevision, fmt: str) -> tuple[bytes, str, str]:
    eq = mds_service.equipment_of(db, rev)
    rd = mds_service.revision_dict(db, rev)
    fields = []
    for g in rd["groups"]:
        for f in g["fields"]:
            if f["extraction_method"] == "manual_entry":
                source = f"Manual entry ({f['reviewed_by_name']}: {f['manual_reason']})"
            elif f["source"]:
                source = f"{f['source']['document_name']} · {f['source']['label']}"
            else:
                source = ""
            notes = []
            if f["derivation"]:
                d = f["derivation"]
                notes.append(f"{d['rule_id']} {d['decision']}: {d['explanation']}")
            notes += [f"Demo assumption {c}" for c in f["demo_assumptions"]]
            if f["na_reason"]:
                notes.append(f"N/A: {f['na_reason']}")
            original = " ".join(x for x in [f["original_value"], f["original_unit"]] if x)
            fields.append(
                MdsExportField(
                    group_name=g["name"],
                    display_name=f["display_name"],
                    display_value=f["display_value"] or "",
                    status=STATUS_LABELS[f["status"]],
                    original=original,
                    source=source,
                    method=f["extraction_method_label"] or "",
                    confidence=f["confidence"] or "",
                    notes="; ".join(notes),
                )
            )
    validation = [
        {"rule_id": r.rule_id, "severity": r.severity, "outcome": r.outcome, "message": r.message}
        for r in db.scalars(select(ValidationResult).where(ValidationResult.revision_id == rev.id))
    ]
    watermark = not (rev.state == "approved" and rev.issued_at is not None)
    inp = MdsExportInput(
        header=_header(db, eq, user),
        revision_label=rd["label"],
        state=rev.state,
        watermark=watermark,
        schema_label=rd["schema_label"],
        content_sha256=rev.content_sha256,
        approved_by=rd["approved_by_name"],
        approved_at=rd["approved_at"],
        fields=fields,
        validation=validation,
        demo_assumptions=[
            {"code": d["code"], "text": d["text"]} for d in domain.demo_assumptions()
        ],
    )
    data = exports.mds_pdf(inp) if fmt == "pdf" else exports.mds_xlsx(inp)
    name = f"MDS_{eq.tag}_{rd['label'].split(' (')[0].replace(' ', '')}.{fmt}"
    _save(db, user, "mds_revision", rev.id, f"mds_{fmt}", name, data, watermark, eq.project_id)
    return data, name, PDF if fmt == "pdf" else XLSX


def _evidence_text(res: dict) -> str:
    if not res["evidence"]:
        return "No evidence found"
    return " | ".join(
        f"{e.get('document_name') or ''} · {e.get('label')}: “{e['quote']}”"
        for e in res["evidence"]
    )


def _review_text(res: dict) -> str:
    if res["review_state"] == "confirmed":
        return f"Confirmed by {res['reviewed_by_name']}"
    if res["review_state"] == "overridden":
        return f"Overridden by {res['reviewed_by_name']}: {res['override_reason']}"
    return "Unreviewed"


def compliance_export(db: Session, user: User, run: ComplianceRun) -> tuple[bytes, str, str]:
    rd = comp.run_dict(db, run)
    offer = comp.get_offer(db, run.vendor_offer_id)
    eq = db.get(Equipment, offer.equipment_id)
    rows = [
        ComplianceExportRow(
            item=r["title"],
            required=r["required_display"],
            offered=r["offered_display"],
            classification=domain.CLASS_LABELS[r["effective_classification"]],
            explanation=r["explanation"],
            rule=r["rule_text"],
            evidence=_evidence_text(r),
            clarification=(r["clarification"] or {}).get("text", ""),
            review=_review_text(r),
        )
        for r in rd["results"]
    ]
    inp = ComplianceExportInput(
        header=_header(db, eq, user),
        vendor_name=rd["vendor_name"],
        offer_reference=offer.reference or "",
        mds_revision_label=rd["mds_revision_label"],
        analysis_mode=rd["analysis_label"],
        rows=rows,
        not_checked=[n["display_name"] for n in rd["not_checked"]],
    )
    data = exports.compliance_xlsx(inp)
    name = f"Compliance_{eq.tag}_{rd['vendor_name'].replace(' ', '')}.xlsx"
    _save(db, user, "compliance_run", run.id, "compliance_xlsx", name, data, False, eq.project_id)
    return data, name, XLSX


def _registers(
    db: Session, eq: Equipment
) -> tuple[list[ClarificationExportRow], list[DeviationExportRow]]:
    clars, devs = [], []
    for offer, run in comp.equipment_runs(db, eq.id):
        vendor = comp.offer_dict(db, offer)["vendor_name"]
        for res in db.scalars(
            select(ComplianceResult)
            .where(ComplianceResult.run_id == run.id)
            .order_by(ComplianceResult.order)
        ):
            q = db.scalar(
                select(ClarificationQuestion).where(ClarificationQuestion.result_id == res.id)
            )
            if q is not None:
                clars.append(
                    ClarificationExportRow(
                        vendor=vendor,
                        item=res.title,
                        classification=domain.CLASS_LABELS[res.effective_classification],
                        question=q.text,
                        status=q.status.capitalize(),
                    )
                )
        for d in db.scalars(select(DeviationRecord).where(DeviationRecord.run_id == run.id)):
            dd = comp.deviation_dict(db, d)
            sev = d.severity.capitalize() + (
                " (confirmed)" if d.severity_confirmed else " (proposed, DA-009)"
            )
            devs.append(
                DeviationExportRow(
                    number=dd["number"],
                    vendor=vendor,
                    item=d.title,
                    required=d.required_display,
                    offered=d.offered_display,
                    description=d.description,
                    severity=sev,
                    status=d.status.capitalize(),
                )
            )
    return clars, devs


def registers_export(db: Session, user: User, eq: Equipment) -> tuple[bytes, str, str]:
    rev = mds_service.latest_approved(db, eq.id)
    clars, devs = _registers(db, eq)
    inp = RegisterExportInput(
        header=_header(db, eq, user),
        mds_revision_label=mds_service.revision_label(rev) if rev else "",
        clarifications=clars,
        deviations=devs,
    )
    data = exports.registers_xlsx(inp)
    name = f"Registers_{eq.tag}.xlsx"
    _save(db, user, "equipment", eq.id, "registers_xlsx", name, data, False, eq.project_id)
    return data, name, XLSX


def tbe_export(db: Session, user: User, ev: TbeEvaluation, fmt: str) -> tuple[bytes, str, str]:
    eq = db.get(Equipment, ev.equipment_id)
    ed = tbe_service.evaluation_dict(db, ev)
    cfg = ed["configuration"]
    clars, devs = _registers(db, eq)
    titles: list[str] = []
    vendors = []
    missing = []
    for s in ed["scores"]:
        items = {}
        for it in s["items"]:
            if it["title"] not in titles:
                titles.append(it["title"])
            items[it["title"]] = domain.CLASS_LABELS[it["classification"]]
            if it["classification"] == "missing":
                missing.append(f"{s['vendor_name']}: {it['title']}")
        vendors.append(
            TbeVendorColumn(
                vendor=s["vendor_name"],
                technical_compliance=s["technical_compliance"] or "n/a",
                deviation_score=s["deviation_score"] or "n/a",
                completeness=s["completeness"] or "n/a",
                total=s["total"] or "n/a",
                rank=str(s["rank"]) if s["rank"] else "",
                items=items,
            )
        )
    approval = (
        f"Approved by {ed['approved_by_name']} at {ed['approved_at']}"
        if ev.state == "approved"
        else f"Not approved (state: {ev.state})"
    )
    inp = TbeExportInput(
        header=_header(db, eq, user),
        mds_revision_label=ed["mds_revision_label"],
        state=ev.state.capitalize(),
        provisional=ev.provisional,
        provisional_reasons=ed["provisional_reasons"],
        weights={
            "Technical compliance": cfg["weights"].get("technical_compliance", ""),
            "Deviation": cfg["weights"].get("deviation", ""),
            "Completeness": cfg["weights"].get("completeness", ""),
        },
        severity_weights=cfg["severity_weights"],
        completeness_credit=cfg["completeness_credit"],
        assumption_note=(
            f"Weights and formulas are demonstration assumptions ({cfg['assumption']})."
        ),
        item_titles=titles,
        vendors=vendors,
        major_deviations=[
            d
            for d in devs
            if d.severity.lower().startswith(("major", "critical")) and d.status == "Open"
        ],
        missing_information=missing,
        clarifications=[c for c in clars if c.question != "No clarification needed."],
        technical_summary=ev.technical_summary or "",
        engineer_comments=ev.engineer_comments or "",
        approval_status=approval,
        formula_text=ed["formula_text"],
    )
    data = exports.tbe_pdf(inp) if fmt == "pdf" else exports.tbe_xlsx(inp)
    name = f"TBE_{eq.tag}.{fmt}"
    _save(
        db,
        user,
        "tbe_evaluation",
        ev.id,
        f"tbe_{fmt}",
        name,
        data,
        ev.state != "approved",
        eq.project_id,
    )
    return data, name, PDF if fmt == "pdf" else XLSX


def document_bytes(doc: Document) -> bytes:
    return storage.read(doc.storage_key)


__all__ = ["mds_export", "compliance_export", "registers_export", "tbe_export", "username"]
