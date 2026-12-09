"""Compliance service: stored analysis label (P11), enqueue audit (P7), override deviation audit."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from tests.conftest import DATASETS
from tests.e2e.test_worked_example_p101 import VENDOR_FILES, _approved_mds
from tests.fakes.llm import FakeLlmProvider

needs_data = pytest.mark.skipif(
    not (DATASETS / "manifest.json").exists(), reason="run 'python -m app.cli gen-demo-data' first"
)


def _offer(api, eid: str, vendor: str) -> dict:
    path = DATASETS / VENDOR_FILES[vendor]
    return api.post(
        "eng1",
        f"/equipment/{eid}/offers",
        expect=201,
        data={"vendor_name": vendor},
        files={"file": (path.name, path.read_bytes())},
    ).json()


def _audit(action: str, entity_id: str | None = None) -> list:
    from app.db import get_sessionmaker
    from app.models import AuditLog

    q = select(AuditLog).where(AuditLog.action == action)
    if entity_id is not None:
        q = q.where(AuditLog.entity_id == entity_id)
    with get_sessionmaker()() as db:
        rows = list(db.scalars(q.order_by(AuditLog.id)))
        db.expunge_all()
        return rows


def _no_probe(*_a, **_kw):
    raise AssertionError("reading a run must not probe the LLM server")


def test_analysis_label_comes_from_the_stored_run(monkeypatch) -> None:
    from app.llm import factory
    from app.models import ComplianceRun
    from app.services.compliance import analysis_label

    monkeypatch.setattr(factory, "_server_has_model", _no_probe)
    monkeypatch.setattr(factory, "get_llm_status", _no_probe)
    ai = ComplianceRun(llm_mode="ai", llm_model="qwen3:4b")
    assert analysis_label(ai) == "Local AI (qwen3:4b)"
    # Legacy AI run from before the model was recorded: still an AI run, no model invented.
    assert analysis_label(ComplianceRun(llm_mode="ai", llm_model=None)) == "Local AI"
    assert analysis_label(ComplianceRun(llm_mode="no_ai")) == factory.NO_AI_LABEL


@needs_data
def test_ai_run_keeps_its_label_when_the_llm_goes_offline(api, monkeypatch) -> None:
    from app.services import compliance, documents

    _, e, _ = _approved_mds(api)
    offer = _offer(api, e["id"], "Vendor B")
    # Extraction stays rule-based; the compliance run "has" a local model.
    monkeypatch.setattr(documents, "get_provider", lambda _s: None)
    monkeypatch.setattr(
        compliance, "get_provider", lambda _s: FakeLlmProvider(model="qwen3:4b")
    )
    job = api.post("eng1", f"/offers/{offer['id']}/compliance-runs", expect=202).json()
    assert api.get("eng1", f"/jobs/{job['id']}")["status"] == "succeeded"

    # Later the server is gone / another model is configured: reads must not change the label
    # and must not probe the server.
    from app.llm import factory

    monkeypatch.setattr(factory, "_server_has_model", _no_probe)
    monkeypatch.setattr(compliance, "get_provider", _no_probe)
    run = api.get("eng1", f"/offers/{offer['id']}/compliance")
    assert run["llm_mode"] == "ai"
    assert run["analysis_label"] == "Local AI (qwen3:4b)"
    off = api.get("eng1", f"/offers/{offer['id']}")
    assert off["current_run"]["analysis_label"] == "Local AI (qwen3:4b)"
    runs = _audit("compliance.run", run["id"])
    assert runs and runs[0].after["llm_model"] == "qwen3:4b"


@needs_data
def test_enqueue_is_audited_in_the_same_transaction(api) -> None:
    """Background mode: the run request is on record even before (or without) the job running."""
    from app.db import get_sessionmaker
    from app.models import AuditLog, ProcessingJob, User, VendorOffer
    from app.services import compliance

    _, e, _ = _approved_mds(api)
    offer = _offer(api, e["id"], "Vendor A")
    with get_sessionmaker()() as db:
        user = db.scalar(select(User).where(User.username == "eng1"))
        job = compliance.enqueue_run(db, user, db.get(VendorOffer, offer["id"]))
        pending = [
            a for a in db.new if isinstance(a, AuditLog) and a.action == "compliance.run_requested"
        ]
        assert len(pending) == 1  # added to the caller's transaction, not committed separately
        db.commit()
        job_id = job.id
        assert db.get(ProcessingJob, job_id).status == "queued"
    rows = _audit("compliance.run_requested", offer["id"])
    assert len(rows) == 1
    row = rows[0]
    assert row.actor_name == "eng1" and row.entity_type == "vendor_offer"
    assert row.after["job_id"] == job_id
    assert row.after["mds_revision_id"] == offer["mds_revision_id"]


@needs_data
def test_enqueue_without_document_writes_no_audit(api) -> None:
    from app.db import get_sessionmaker
    from app.errors import ApiError
    from app.models import Document, User, VendorOffer
    from app.services import compliance

    _, e, _ = _approved_mds(api)
    offer = _offer(api, e["id"], "Vendor A")
    with get_sessionmaker()() as db:
        for d in db.scalars(select(Document).where(Document.vendor_offer_id == offer["id"])):
            d.status = "deleted"
        db.commit()
        user = db.scalar(select(User).where(User.username == "eng1"))
        with pytest.raises(ApiError):
            compliance.enqueue_run(db, user, db.get(VendorOffer, offer["id"]))
        db.rollback()
    assert _audit("compliance.run_requested", offer["id"]) == []


@needs_data
def test_override_audits_deviation_open_withdraw_reopen(api) -> None:
    _, e, _ = _approved_mds(api)
    offer = _offer(api, e["id"], "Vendor A")
    api.post("eng1", f"/offers/{offer['id']}/compliance-runs", expect=202)
    run = api.get("eng1", f"/offers/{offer['id']}/compliance")
    casing = next(r for r in run["results"] if r["item_key"] == "casing_material")
    assert casing["effective_classification"] == "missing" and casing["deviation"] is None
    rid = casing["id"]

    # missing -> deviating: a new deviation is opened and gets its own audit row.
    res = api.post(
        "eng1",
        f"/compliance-results/{rid}/override",
        json={"classification": "deviating", "reason": "Vendor confirmed WCB is not offered"},
    ).json()
    dev = res["deviation"]
    assert dev is not None and dev["status"] == "open"
    opened = _audit("deviation.open", dev["id"])
    assert len(opened) == 1
    assert opened[0].after["status"] == "open" and opened[0].after["result_id"] == rid
    assert opened[0].actor_name == "eng1" and opened[0].reason
    ov = _audit("compliance.override", rid)
    assert ov[-1].before["deviation"] is None
    assert ov[-1].after["deviation"]["id"] == dev["id"]
    assert ov[-1].after["deviation"]["status"] == "open"

    # deviating -> unclear: the deviation is withdrawn; the override audit shows it.
    api.post(
        "eng1",
        f"/compliance-results/{rid}/override",
        json={"classification": "unclear", "reason": "Vendor statement is ambiguous after all"},
    )
    ov = _audit("compliance.override", rid)
    assert ov[-1].before["deviation"] == {**ov[-1].before["deviation"], "status": "open"}
    assert ov[-1].after["deviation"]["id"] == dev["id"]
    assert ov[-1].after["deviation"]["status"] == "withdrawn"

    # unclear -> deviating again: the same deviation is reopened, no second "open" row.
    api.post(
        "eng1",
        f"/compliance-results/{rid}/override",
        json={"classification": "deviating", "reason": "Vendor clarified: different material"},
    )
    ov = _audit("compliance.override", rid)
    assert ov[-1].before["deviation"]["status"] == "withdrawn"
    assert ov[-1].after["deviation"] == {**ov[-1].after["deviation"], "id": dev["id"]}
    assert ov[-1].after["deviation"]["status"] == "open"
    assert len(_audit("deviation.open", dev["id"])) == 1
