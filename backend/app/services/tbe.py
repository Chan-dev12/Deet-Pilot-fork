"""TBE configurations, evaluations, scores, provisional state and approval (D16, P13)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, domain
from app.db import utcnow
from app.engines import tbe as tbe_engine
from app.engines.formatting import plain
from app.engines.types import TbeConfig, TbeItemInput
from app.errors import conflict, forbidden, unprocessable
from app.models import (
    ComplianceResult,
    DeviationRecord,
    Equipment,
    TbeConfiguration,
    TbeEvaluation,
    TbeScore,
    User,
    Vendor,
)
from app.services import compliance as comp
from app.services import mds as mds_service

WEIGHT_KEYS = ("technical_compliance", "deviation", "completeness")
DEFAULT_NAME = "Default (DA-010)"
# Id of the project's default configuration before it is saved (F5: a GET never writes). It is
# accepted wherever a configuration id is expected and saved, with an audit row, on first use.
DEFAULT_ID_PREFIX = "default:"
_EVAL_CACHE = "dsp_tbe_evaluation"


def _dec_map(d: dict, keys) -> dict[str, Decimal]:
    out = {}
    for k in keys:
        if k not in d:
            raise unprocessable(f"Missing value '{k}'.")
        try:
            out[k] = Decimal(str(d[k]))
        except InvalidOperation as exc:
            raise unprocessable(f"'{k}' must be a number.") from exc
    return out


def to_engine_config(c: TbeConfiguration) -> TbeConfig:
    w = _dec_map(c.weights, WEIGHT_KEYS)
    return TbeConfig(
        weight_technical_compliance=w["technical_compliance"],
        weight_deviation=w["deviation"],
        weight_completeness=w["completeness"],
        severity_weights=_dec_map(c.severity_weights, ("minor", "major", "critical")),
        completeness_credit=_dec_map(
            c.completeness_credit, ("compliant", "deviating", "unclear", "missing")
        ),
    )


def config_dict(c: TbeConfiguration) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "weights": c.weights,
        "severity_weights": c.severity_weights,
        "completeness_credit": c.completeness_credit,
        "assumption": c.assumption,
        "saved": True,
    }


def default_config_id(project_id: str) -> str:
    return DEFAULT_ID_PREFIX + project_id


def _default_values() -> dict:
    d = tbe_engine.load_default_config(domain.config_dir())
    return {
        "weights": {
            "technical_compliance": plain(d.weight_technical_compliance),
            "deviation": plain(d.weight_deviation),
            "completeness": plain(d.weight_completeness),
        },
        "severity_weights": {k: plain(v) for k, v in d.severity_weights.items()},
        "completeness_credit": {k: plain(v) for k, v in d.completeness_credit.items()},
    }


def project_configs(db: Session, project_id: str) -> list[TbeConfiguration]:
    return list(
        db.scalars(
            select(TbeConfiguration)
            .where(TbeConfiguration.project_id == project_id)
            .order_by(TbeConfiguration.created_at)
        )
    )


def list_configs(db: Session, project_id: str) -> list[dict]:
    """Read-only. With nothing saved yet, the DA-010 default is listed unsaved (saved: False)."""
    saved = project_configs(db, project_id)
    if saved:
        return [config_dict(c) for c in saved]
    return [
        {
            "id": default_config_id(project_id),
            "name": DEFAULT_NAME,
            **_default_values(),
            "assumption": "DA-010",
            "saved": False,
        }
    ]


def ensure_default_config(db: Session, user: User, project_id: str) -> TbeConfiguration:
    """The project's first configuration; saves the DA-010 default (audited) if there is none."""
    existing = db.scalar(
        select(TbeConfiguration)
        .where(TbeConfiguration.project_id == project_id)
        .order_by(TbeConfiguration.created_at)
        .limit(1)
    )
    if existing:
        return existing
    c = TbeConfiguration(
        project_id=project_id,
        name=DEFAULT_NAME,
        **_default_values(),
        assumption="DA-010",
        created_by=user.id,
    )
    db.add(c)
    db.flush()
    audit.record(
        db,
        user,
        "tbe.config.create_default",
        "tbe_configuration",
        c.id,
        project_id=project_id,
        after=config_dict(c),
    )
    return c


def resolve_config(
    db: Session, user: User, project_id: str, configuration_id: str
) -> TbeConfiguration | None:
    """A saved configuration of this project, or the default (saved now, audited) by its id."""
    if configuration_id == default_config_id(project_id):
        return ensure_default_config(db, user, project_id)
    cfg = db.get(TbeConfiguration, configuration_id)
    if cfg is None or cfg.project_id != project_id:
        return None
    return cfg


def _same_as_default(c: TbeConfiguration) -> bool:
    d = _default_values()

    def same(a: dict, b: dict) -> bool:
        try:
            return set(a) == set(b) and all(Decimal(str(a[k])) == Decimal(b[k]) for k in b)
        except InvalidOperation:
            return False

    return all(
        same(getattr(c, group), d[group])
        for group in ("weights", "severity_weights", "completeness_credit")
    )


def _used_by_non_draft(db: Session, c: TbeConfiguration) -> bool:
    return (
        db.scalar(
            select(TbeEvaluation.id)
            .where(TbeEvaluation.configuration_id == c.id, TbeEvaluation.state != "draft")
            .limit(1)
        )
        is not None
    )


def save_config(
    db: Session, user: User, project_id: str, body: dict, existing: TbeConfiguration | None = None
) -> TbeConfiguration:
    name = (body.get("name") or "").strip()
    if not name:
        raise unprocessable("A name is required.")
    if existing is not None and _used_by_non_draft(db, existing):
        # P6/P7: a submitted or approved TBE must keep showing the weights it was scored with.
        raise conflict(
            "This configuration is used by a submitted or approved TBE and cannot be changed. "
            "Save your changes as a new configuration instead.",
            blockers=[
                {
                    "code": "CONFIG_IN_USE",
                    "message": "Used by a submitted or approved TBE.",
                    "field_key": None,
                }
            ],
        )
    if existing is None:
        # Keep the DA-010 default available as the project's first configuration.
        ensure_default_config(db, user, project_id)
    c = existing or TbeConfiguration(
        project_id=project_id, name=name, weights={}, severity_weights={}, completeness_credit={}
    )
    before = config_dict(c) if existing else None
    c.name = name
    c.weights = {k: str(v) for k, v in (body.get("weights") or {}).items()}
    c.severity_weights = {k: str(v) for k, v in (body.get("severity_weights") or {}).items()}
    c.completeness_credit = {k: str(v) for k, v in (body.get("completeness_credit") or {}).items()}
    errors = tbe_engine.validate_config(to_engine_config(c))
    if errors:
        raise unprocessable("; ".join(errors), errors=[{"loc": ["body"], "msg": e} for e in errors])
    # The label says whether the values differ from the DA-010 defaults (a rename is no edit).
    c.assumption = "DA-010" if _same_as_default(c) else "DA-010 (edited)"
    if existing is None:
        c.created_by = user.id
        db.add(c)
    db.flush()
    audit.record(
        db,
        user,
        "tbe.config.save",
        "tbe_configuration",
        c.id,
        project_id=project_id,
        before=before,
        after=config_dict(c),
    )
    return c


def current(db: Session, eq: Equipment) -> TbeEvaluation | None:
    return db.scalar(
        select(TbeEvaluation)
        .where(TbeEvaluation.equipment_id == eq.id)
        .order_by(TbeEvaluation.created_at.desc())
        .limit(1)
    )


def _evaluate(db: Session, ev: TbeEvaluation) -> tuple[list[str], list[dict]]:
    """Read-only: score every current compliance run and list the provisional reasons (P13)."""
    config = to_engine_config(db.get(TbeConfiguration, ev.configuration_id))
    reasons: list[str] = []
    rows = comp.equipment_runs(db, ev.equipment_id)
    if not rows:
        reasons.append("No vendor offer has a compliance run yet.")
    evaluated: list[dict] = []
    for offer, run in rows:
        vendor = db.get(Vendor, offer.vendor_id)
        if run.mds_revision_id != ev.mds_revision_id:
            reasons.append(f"{vendor.name}: compliance run is against another MDS revision.")
        results = list(
            db.scalars(
                select(ComplianceResult)
                .where(ComplianceResult.run_id == run.id)
                .order_by(ComplianceResult.order)
            )
        )
        unreviewed = [r.title for r in results if r.review_state == "unreviewed"]
        if unreviewed:
            reasons.append(
                f"{vendor.name}: {len(unreviewed)} compliance result(s) not confirmed "
                f"({', '.join(unreviewed)})."
            )
        items, item_view = [], []
        for r in results:
            sev = None
            if r.effective_classification == "deviating":
                dev = db.scalar(
                    select(DeviationRecord).where(
                        DeviationRecord.result_id == r.id, DeviationRecord.status == "open"
                    )
                )
                if dev is not None:
                    sev = dev.severity
                    if not dev.severity_confirmed:
                        reasons.append(
                            f"{vendor.name}: severity of '{r.title}' deviation not "
                            f"confirmed (proposed {dev.proposed_severity}, DA-009)."
                        )
            items.append(
                TbeItemInput(
                    item_key=r.item_key, classification=r.effective_classification, severity=sev
                )
            )
            item_view.append(
                {
                    "item_key": r.item_key,
                    "title": r.title,
                    "classification": r.effective_classification,
                    "severity": sev,
                }
            )
        evaluated.append(
            {
                "offer": offer,
                "run": run,
                "vendor": vendor,
                "result": tbe_engine.score(items, config),
                "items": item_view,
            }
        )
    return reasons, evaluated


def _compute(db: Session, ev: TbeEvaluation) -> None:
    for s in db.scalars(select(TbeScore).where(TbeScore.evaluation_id == ev.id)):
        db.delete(s)
    db.flush()
    reasons, evaluated = _evaluate(db, ev)
    scores = []
    for e in evaluated:
        res = e["result"]
        s = TbeScore(
            evaluation_id=ev.id,
            vendor_offer_id=e["offer"].id,
            compliance_run_id=e["run"].id,
            technical_compliance=res.technical_compliance,
            deviation_score=res.deviation_score,
            completeness=res.completeness,
            total=res.total,
            evaluable=res.evaluable,
            breakdown={
                "explanation": res.explanation,
                "items": e["items"],
                "vendor_name": e["vendor"].name,
            },
        )
        db.add(s)
        scores.append(s)
    ev.provisional = bool(reasons)
    ev.provisional_reasons = reasons
    if not ev.provisional:
        ranked = sorted([s for s in scores if s.total is not None], key=lambda s: -s.total)
        prev, rank = None, 0
        for i, s in enumerate(ranked, start=1):
            if s.total != prev:
                rank, prev = i, s.total
            s.rank = rank
    db.flush()


def _stale_reasons(db: Session, ev: TbeEvaluation) -> list[str]:
    """Differences between the stored (submitted) scores and the current compliance data."""
    _, evaluated = _evaluate(db, ev)
    stored = {
        s.vendor_offer_id: s
        for s in db.scalars(select(TbeScore).where(TbeScore.evaluation_id == ev.id))
    }
    current = {e["offer"].id: e for e in evaluated}
    out: list[str] = []
    for oid in sorted(set(stored) | set(current)):
        s, e = stored.get(oid), current.get(oid)
        if s is None or e is None:
            name = e["vendor"].name if e else (s.breakdown or {}).get("vendor_name", oid)
            out.append(f"{name}: vendor offers changed since submission.")
        elif (
            s.compliance_run_id != e["run"].id
            or (s.breakdown or {}).get("items") != e["items"]
            or s.total != e["result"].total
        ):
            out.append(f"{e['vendor'].name}: compliance data changed since submission.")
    return out


def create_or_recalculate(
    db: Session, user: User, eq: Equipment, configuration_id: str
) -> TbeEvaluation:
    cfg = resolve_config(db, user, eq.project_id, configuration_id)
    if cfg is None:
        raise unprocessable("Unknown TBE configuration for this project.")
    rev = mds_service.latest_approved(db, eq.id)
    if rev is None:
        raise conflict("The TBE needs an approved MDS revision.")
    ev = current(db, eq)
    if ev is None or ev.state == "approved":
        ev = TbeEvaluation(
            equipment_id=eq.id, mds_revision_id=rev.id, configuration_id=cfg.id, created_by=user.id
        )
        db.add(ev)
        db.flush()
        action = "tbe.create"
    else:
        if ev.state != "draft":
            raise conflict("A submitted TBE cannot be recalculated.")
        ev.configuration_id, ev.mds_revision_id = cfg.id, rev.id
        action = "tbe.recalculate"
    _compute(db, ev)
    audit.record(
        db,
        user,
        action,
        "tbe_evaluation",
        ev.id,
        project_id=eq.project_id,
        after={"configuration_id": cfg.id, "provisional": ev.provisional},
    )
    return ev


def recalculate(db: Session, user: User, ev: TbeEvaluation) -> TbeEvaluation:
    if ev.state != "draft":
        raise conflict("Only a draft TBE can be recalculated.")
    _compute(db, ev)
    eq = db.get(Equipment, ev.equipment_id)
    audit.record(
        db,
        user,
        "tbe.recalculate",
        "tbe_evaluation",
        ev.id,
        project_id=eq.project_id,
        after={"provisional": ev.provisional},
    )
    return ev


def update_text(db: Session, user: User, ev: TbeEvaluation, body: dict) -> TbeEvaluation:
    if ev.state == "approved":
        raise conflict("An approved TBE cannot be edited.")
    before = {"engineer_comments": ev.engineer_comments, "technical_summary": ev.technical_summary}
    if "engineer_comments" in body:
        ev.engineer_comments = body["engineer_comments"]
    if "technical_summary" in body:
        ev.technical_summary = body["technical_summary"]
    eq = db.get(Equipment, ev.equipment_id)
    audit.record(
        db,
        user,
        "tbe.edit",
        "tbe_evaluation",
        ev.id,
        project_id=eq.project_id,
        before=before,
        after={
            "engineer_comments": ev.engineer_comments,
            "technical_summary": ev.technical_summary,
        },
    )
    return ev


def submit(db: Session, user: User, ev: TbeEvaluation) -> TbeEvaluation:
    if ev.state != "draft":
        raise conflict("Only a draft TBE can be submitted.")
    _compute(db, ev)
    if ev.provisional:
        # P13 / D33: a provisional TBE can never be approved, so it cannot be submitted either.
        raise conflict(
            "A provisional TBE cannot be submitted. Confirm every compliance result and "
            "deviation severity first.",
            blockers=[
                {"code": "PROVISIONAL", "message": r, "field_key": None}
                for r in ev.provisional_reasons
            ],
        )
    ev.state, ev.submitted_by, ev.submitted_at = "submitted", user.id, utcnow()
    eq = db.get(Equipment, ev.equipment_id)
    audit.record(
        db,
        user,
        "tbe.submit",
        "tbe_evaluation",
        ev.id,
        project_id=eq.project_id,
        after={"state": "submitted", "provisional": ev.provisional},
    )
    return ev


def approve(db: Session, user: User, ev: TbeEvaluation) -> TbeEvaluation:
    if ev.state != "submitted":
        raise conflict("Only a submitted TBE can be approved.")
    if ev.submitted_by == user.id:
        raise forbidden("The approver must be a different person from the submitter.")
    reasons, _ = _evaluate(db, ev)
    if ev.provisional or reasons:
        raise conflict(
            "A provisional TBE cannot be approved.",
            blockers=[
                {"code": "PROVISIONAL", "message": r, "field_key": None}
                for r in (reasons or ev.provisional_reasons)
            ],
        )
    stale = _stale_reasons(db, ev)
    if stale:
        # D33: never approve scores that no longer match the confirmed compliance data.
        raise conflict(
            "The compliance data changed after this TBE was submitted; it cannot be approved.",
            blockers=[{"code": "STALE", "message": r, "field_key": None} for r in stale],
        )
    ev.state, ev.approved_by, ev.approved_at = "approved", user.id, utcnow()
    eq = db.get(Equipment, ev.equipment_id)
    audit.record(
        db,
        user,
        "tbe.approve",
        "tbe_evaluation",
        ev.id,
        project_id=eq.project_id,
        after={"state": "approved"},
    )
    return ev


def formula_text(cfg: TbeConfiguration) -> list[str]:
    w = cfg.weights
    return [
        "W = Σ item importance (importance = 1 per requirement item, DA-010)",
        "Technical compliance TC = 100 × Σ w[Compliant] / W",
        "Deviation score DS = 100 × (1 − Σ over Deviating items w × severity weight / W)",
        "Completeness CO = 100 × Σ w × credit[classification] / W",
        f"Total = ({w.get('technical_compliance')} × TC + {w.get('deviation')} × DS + "
        f"{w.get('completeness')} × CO) / 100",
        f"Severity weights: {cfg.severity_weights}; completeness credit: {cfg.completeness_credit}",
    ]


def evaluation_dict(db: Session, ev: TbeEvaluation) -> dict:
    from app.models import MdsRevision
    from app.services.serialize import dec, iso, username

    cfg = db.get(TbeConfiguration, ev.configuration_id)
    scores = []
    for s in db.scalars(select(TbeScore).where(TbeScore.evaluation_id == ev.id)):
        b = s.breakdown or {}
        scores.append(
            {
                "vendor_name": b.get("vendor_name"),
                "offer_id": s.vendor_offer_id,
                "technical_compliance": dec(s.technical_compliance),
                "deviation_score": dec(s.deviation_score),
                "completeness": dec(s.completeness),
                "total": dec(s.total),
                "evaluable": s.evaluable,
                "rank": None if ev.provisional else s.rank,
                "explanation": b.get("explanation", []),
                "items": b.get("items", []),
            }
        )
    scores.sort(key=lambda x: x["vendor_name"] or "")
    rev = db.get(MdsRevision, ev.mds_revision_id)
    return {
        "id": ev.id,
        "state": ev.state,
        "provisional": ev.provisional,
        "provisional_reasons": ev.provisional_reasons or [],
        "configuration": config_dict(cfg),
        "mds_revision_label": mds_service.revision_label(rev),
        "engineer_comments": ev.engineer_comments,
        "technical_summary": ev.technical_summary,
        "submitted_by_name": username(db, ev.submitted_by),
        "submitted_at": iso(ev.submitted_at),
        "approved_by_name": username(db, ev.approved_by),
        "approved_at": iso(ev.approved_at),
        "scores": scores,
        "formula_text": formula_text(cfg),
        "notice": "Technical evaluation only — not a commercial selection",
    }
