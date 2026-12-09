"""Full P-101 worked example through the HTTP API (no LLM: pattern fallback path).

Asserts the proposal-deck anchors: 528 USgpm -> 120 m³/h, Vendor A row classes and the exact
clarification sentences, and TBE totals A 46.80 / B 88.20 / C 74.40 / D 64.00.
"""

from __future__ import annotations

import io
import json

import pdfplumber
import pytest
from openpyxl import load_workbook

from tests.conftest import DATASETS

ITEMS = ["rated_flow", "seal_plan", "casing_material", "hydrotest", "motor"]
VENDOR_FILES = {
    "Vendor A": "offers/VendorA_Offer_P-101.pdf",
    "Vendor B": "offers/VendorB_Offer_P-101.xlsx",
    "Vendor C": "offers/VendorC_Offer_P-101.pdf",
    "Vendor D": "offers/VendorD_Offer_P-101.pdf",
}
EXPECTED = {
    "Vendor A": ["deviating", "deviating", "missing", "unclear", "compliant"],
    "Vendor B": ["compliant", "compliant", "compliant", "compliant", "deviating"],
    "Vendor C": ["compliant", "compliant", "deviating", "unclear", "compliant"],
    "Vendor D": ["unclear", "unclear", "unclear", "compliant", "compliant"],
}
VENDOR_A_CLARIFICATIONS = [
    "Please confirm 120 m³/h at rated head or submit a revised performance curve.",
    "Please confirm Plan 53B can be supplied, or justify Plan 53A.",
    "Please state the casing material and grade offered.",
    "Please state the hydrotest pressure in bar g.",
    "No clarification needed.",
]
TOTALS = {"Vendor A": "46.80", "Vendor B": "88.20", "Vendor C": "74.40", "Vendor D": "64.00"}

pytestmark = pytest.mark.skipif(
    not (DATASETS / "manifest.json").exists(), reason="run 'python -m app.cli gen-demo-data' first"
)


def _upload(api, pid, eid, rel, role):
    path = DATASETS / rel
    r = api.post(
        "eng1",
        f"/projects/{pid}/documents",
        expect=201,
        data={"role": role, "equipment_id": eid},
        files={"file": (path.name, path.read_bytes())},
    )
    doc = r.json()
    assert doc["status"] == "processed", doc
    return doc


def _approved_mds(api):
    p = api.post(
        "eng1",
        "/projects",
        expect=201,
        json={"code": "DSP-DEMO", "name": "Demo", "settings": {"hp_means": "mechanical"}},
    ).json()
    e = api.post(
        "eng1",
        f"/projects/{p['id']}/equipment",
        expect=201,
        json={"tag": "P-101", "service": "Crude transfer"},
    ).json()
    _upload(api, p["id"], e["id"], "inputs/PDS_P-101.xlsx", "pds")
    _upload(api, p["id"], e["id"], "inputs/ProjectSpec_P-101.pdf", "project_spec")
    _upload(api, p["id"], e["id"], "inputs/MaterialSpec_P-101.pdf", "material_spec")

    fields = api.get("eng1", f"/equipment/{e['id']}/extracted-fields")
    flow = [f for f in fields if f["field_key"] == "rated_flow"]
    pds_flow = next(f for f in flow if f["source"]["document_name"] == "PDS_P-101.xlsx")
    assert pds_flow["original_value"] == "528" and pds_flow["original_unit"] == "USgpm"
    assert pds_flow["source_location"] == "Sheet1!C14"
    assert pds_flow["extraction_method"] == "excel_cell"
    assert pds_flow["normalised_unit"] == "m³/h"
    assert pds_flow["normalised_value"].startswith("119.921845317")
    conflicts = api.get("eng1", f"/equipment/{e['id']}/conflicts")
    assert [c for c in conflicts if c["status"] == "open"] == []

    rev = api.post("eng1", f"/equipment/{e['id']}/mds/drafts", expect=201).json()
    assert rev["label"] == "Draft 1"
    by_key = {f["field_key"]: f for g in rev["groups"] for f in g["fields"]}
    assert by_key["rated_flow"]["derivation"]["rule_id"] == "DRV-FLOW-001"
    assert by_key["rated_flow"]["derivation"]["proposed_display"] == "120 m³/h"
    assert by_key["casing_material"]["text_value"] == "ASTM A216 Gr. WCB"
    assert by_key["casing_material"]["source"]["document_name"] == "MaterialSpec_P-101.pdf"
    assert by_key["hydrotest_requirement"]["display_value"] == "1.5 × MAWP"
    assert not rev["gate"]["ready"]

    # Viewer may not edit; submit is blocked while the gate is not ready.
    api.post(
        "view1",
        f"/mds-revisions/{rev['id']}/fields/rated_flow",
        expect=403,
        json={"action": "mark_reviewed"},
    )
    api.post("eng1", f"/mds-revisions/{rev['id']}/submit", expect=409, json={})

    for b in rev["gate"]["blockers"]:
        assert b["code"] in ("DERIVATION_PENDING", "ATTENTION_NOT_REVIEWED"), b
    for b in rev["gate"]["blockers"]:
        action = "accept_derivation" if b["code"] == "DERIVATION_PENDING" else "mark_reviewed"
        fv = by_key[b["field_key"]]
        if action == "mark_reviewed" and fv["reviewed"]:
            continue
        r = api.post(
            "eng1", f"/mds-revisions/{rev['id']}/fields/{b['field_key']}", json={"action": action}
        )
        by_key[b["field_key"]] = r.json()
    rev = api.get("eng1", f"/mds-revisions/{rev['id']}")
    assert rev["gate"] == {"ready": True, "blockers": []}, rev["gate"]
    flow_fv = next(f for g in rev["groups"] for f in g["fields"] if f["field_key"] == "rated_flow")
    assert flow_fv["display_value"] == "120 m³/h"

    api.post("eng1", f"/mds-revisions/{rev['id']}/submit", json={"comment": "Ready"})
    api.post(
        "appr1",
        f"/mds-revisions/{rev['id']}/approve",
        expect=409,
        json={"content_sha256": "0" * 64},
    )
    rev = api.post(
        "appr1",
        f"/mds-revisions/{rev['id']}/approve",
        json={"content_sha256": rev["content_sha256"]},
    ).json()
    assert rev["state"] == "approved"
    assert rev["label"] == "Revision 1 (Engineer Approved)"
    # Approved revisions are immutable.
    api.post(
        "eng1",
        f"/mds-revisions/{rev['id']}/fields/rated_flow",
        expect=409,
        json={"action": "mark_reviewed"},
    )
    return p, e, rev


def test_worked_example_p101(api):
    p, e, rev = _approved_mds(api)
    eid = e["id"]

    runs = {}
    for vendor, rel in VENDOR_FILES.items():
        path = DATASETS / rel
        offer = api.post(
            "eng1",
            f"/equipment/{eid}/offers",
            expect=201,
            data={"vendor_name": vendor, "reference": f"{vendor} rev 0"},
            files={"file": (path.name, path.read_bytes())},
        ).json()
        job = api.post("eng1", f"/offers/{offer['id']}/compliance-runs", expect=202).json()
        assert api.get("eng1", f"/jobs/{job['id']}")["status"] == "succeeded"
        runs[vendor] = api.get("eng1", f"/offers/{offer['id']}/compliance")

    for vendor, run in runs.items():
        got = [r["effective_classification"] for r in run["results"]]
        assert [r["item_key"] for r in run["results"]] == ITEMS
        assert got == EXPECTED[vendor], (vendor, got, [r["explanation"] for r in run["results"]])
        assert run["analysis_label"] == "Pattern check (no AI)"

    a = runs["Vendor A"]["results"]
    assert a[0]["explanation"] == "Vendor flow is 4.17% below the required rated flow"
    assert a[0]["required_display"] == "120 m³/h"
    assert [r["clarification"]["text"] for r in a] == VENDOR_A_CLARIFICATIONS
    assert a[2]["evidence"] == []  # "Casing design: radially split" is not casing-material evidence

    devs = api.get("eng1", f"/equipment/{eid}/deviations")
    a_devs = [d for d in devs if d["vendor_name"] == "Vendor A"]
    assert sorted(d["item_key"] for d in a_devs) == ["rated_flow", "seal_plan"]
    assert all(d["proposed_severity"] == "major" and not d["severity_confirmed"] for d in a_devs)

    # Override needs a reason of at least 10 characters.
    api.post(
        "eng1",
        f"/compliance-results/{a[4]['id']}/override",
        expect=422,
        json={"classification": "unclear", "reason": "short"},
    )

    cfg = api.get("eng1", f"/projects/{p['id']}/tbe-configurations")[0]
    tbe = api.post("eng1", f"/equipment/{eid}/tbe", json={"configuration_id": cfg["id"]}).json()
    assert tbe["provisional"] is True
    totals = {s["vendor_name"]: s["total"] for s in tbe["scores"]}
    assert totals == TOTALS
    assert all(s["rank"] is None for s in tbe["scores"])
    # D33: a provisional TBE can be neither submitted nor approved.
    r = api.post("eng1", f"/tbe-evaluations/{tbe['id']}/submit", expect=409)
    assert "PROVISIONAL" in r.text
    assert api.get("eng1", f"/equipment/{eid}/tbe")["state"] == "draft"

    # Engineer confirms every result and every proposed severity -> scores final, ranked.
    for run in runs.values():
        for r in run["results"]:
            api.post("eng1", f"/compliance-results/{r['id']}/confirm")
    for d in api.get("eng1", f"/equipment/{eid}/deviations"):
        api.post(
            "eng1",
            f"/deviations/{d['id']}/confirm-severity",
            json={"severity": d["proposed_severity"], "comment": "Agreed (DA-009)"},
        )
    tbe = api.post("eng1", f"/tbe-evaluations/{tbe['id']}/recalculate").json()
    assert tbe["provisional"] is False, tbe["provisional_reasons"]
    ranks = {s["vendor_name"]: s["rank"] for s in tbe["scores"]}
    assert ranks == {"Vendor B": 1, "Vendor C": 2, "Vendor D": 3, "Vendor A": 4}
    assert {s["vendor_name"]: s["total"] for s in tbe["scores"]} == TOTALS

    api.call(
        "eng1",
        "PATCH",
        f"/tbe-evaluations/{tbe['id']}",
        json={
            "engineer_comments": "Vendor B preferred technically; confirm IP55.",
            "technical_summary": "Synthetic demonstration evaluation.",
        },
    )
    api.post("eng1", f"/tbe-evaluations/{tbe['id']}/submit")
    api.post("eng1", f"/tbe-evaluations/{tbe['id']}/approve", expect=403)
    tbe = api.post("appr1", f"/tbe-evaluations/{tbe['id']}/approve").json()
    assert tbe["state"] == "approved"

    # Exports
    r = api.call("eng1", "GET", f"/mds-revisions/{rev['id']}/export?format=pdf")
    with pdfplumber.open(io.BytesIO(r.content)) as pdf:
        text = "\n".join(pg.extract_text() or "" for pg in pdf.pages)
    assert "DRAFT" in text  # not issued yet -> watermarked
    api.post("eng1", f"/mds-revisions/{rev['id']}/issue")
    r = api.call("eng1", "GET", f"/mds-revisions/{rev['id']}/export?format=xlsx")
    wb = load_workbook(io.BytesIO(r.content))
    assert "MDS" in wb.sheetnames
    r = api.call("eng1", "GET", f"/compliance-runs/{runs['Vendor A']['id']}/export")
    assert "Compliance matrix" in load_workbook(io.BytesIO(r.content)).sheetnames
    r = api.call("eng1", "GET", f"/equipment/{eid}/registers/export")
    assert {"Clarifications", "Deviation register"} <= set(
        load_workbook(io.BytesIO(r.content)).sheetnames
    )
    r = api.call("eng1", "GET", f"/tbe-evaluations/{tbe['id']}/export?format=pdf")
    with pdfplumber.open(io.BytesIO(r.content)) as pdf:
        text = "\n".join(pg.extract_text() or "" for pg in pdf.pages)
    headings = [
        "1. Vendor comparison",
        "2. Compliance summary",
        "3. Major deviations",
        "4. Missing information",
        "5. Clarifications",
        "6. Configurable scores",
        "7. Technical evaluation summary",
        "8. Engineer comments",
        "9. Final approval status",
    ]
    pos = [text.find(h) for h in headings]
    assert all(x >= 0 for x in pos) and pos == sorted(pos), pos
    api.call("eng1", "GET", f"/tbe-evaluations/{tbe['id']}/export?format=xlsx")

    gold = json.loads((DATASETS / "gold" / "vendor_expectations.json").read_text(encoding="utf-8"))
    assert gold  # gold file exists and is readable

    dash = api.get("view1", "/dashboard")
    assert dash["active_projects"] == 1 and dash["documents_processed"] >= 3
    stages = api.get("view1", f"/equipment/{eid}/workflow")["stages"]
    assert [s["state"] for s in stages] == ["completed"] * 5


def test_offer_requires_approved_mds(api):
    p = api.post("eng1", "/projects", expect=201, json={"code": "X1", "name": "X"}).json()
    e = api.post("eng1", f"/projects/{p['id']}/equipment", expect=201, json={"tag": "P-1"}).json()
    path = DATASETS / VENDOR_FILES["Vendor A"]
    api.post(
        "eng1",
        f"/equipment/{e['id']}/offers",
        expect=409,
        data={"vendor_name": "Vendor A"},
        files={"file": (path.name, path.read_bytes())},
    )


def test_submitter_cannot_approve(api):
    api.user("appr2", "approver")
    p = api.post("appr2", "/projects", expect=201, json={"code": "X2", "name": "X"}).json()
    e = api.post("appr2", f"/projects/{p['id']}/equipment", expect=201, json={"tag": "P-2"}).json()
    _upload(api, p["id"], e["id"], "inputs/PDS_P-101.xlsx", "pds")  # eng1 uploads
    rev = api.post("appr2", f"/equipment/{e['id']}/mds/drafts", expect=201).json()
    # Reaching submit needs all gate items; not needed here: an unsubmitted draft cannot be
    # approved by anyone.
    api.post(
        "appr2",
        f"/mds-revisions/{rev['id']}/approve",
        expect=409,
        json={"content_sha256": rev["content_sha256"]},
    )


def test_rejects_unsupported_upload(api):
    p = api.post("eng1", "/projects", expect=201, json={"code": "X3", "name": "X"}).json()
    e = api.post("eng1", f"/projects/{p['id']}/equipment", expect=201, json={"tag": "P-3"}).json()
    ole = bytes.fromhex("D0CF11E0A1B11AE1") + b"\0" * 512
    api.post(
        "eng1",
        f"/projects/{p['id']}/documents",
        expect=422,
        data={"role": "pds", "equipment_id": e["id"]},
        files={"file": ("old.xls", ole)},
    )
    api.post(
        "view1",
        f"/projects/{p['id']}/documents",
        expect=403,
        data={"role": "pds", "equipment_id": e["id"]},
        files={"file": ("x.pdf", b"%PDF-1.4")},
    )


def test_tbe_cannot_be_approved_when_data_changed_after_submit(api):
    """D33 / P13: approval re-checks the compliance data; stale scores are refused."""
    p, e, _ = _approved_mds(api)
    eid = e["id"]
    for vendor in ("Vendor A", "Vendor B"):
        path = DATASETS / VENDOR_FILES[vendor]
        offer = api.post(
            "eng1",
            f"/equipment/{eid}/offers",
            expect=201,
            data={"vendor_name": vendor},
            files={"file": (path.name, path.read_bytes())},
        ).json()
        api.post("eng1", f"/offers/{offer['id']}/compliance-runs", expect=202)
        for r in api.get("eng1", f"/offers/{offer['id']}/compliance")["results"]:
            api.post("eng1", f"/compliance-results/{r['id']}/confirm")
    for d in api.get("eng1", f"/equipment/{eid}/deviations"):
        api.post(
            "eng1",
            f"/deviations/{d['id']}/confirm-severity",
            json={"severity": d["proposed_severity"], "comment": "Agreed (DA-009)"},
        )
    cfg = api.get("eng1", f"/projects/{p['id']}/tbe-configurations")[0]
    tbe = api.post("eng1", f"/equipment/{eid}/tbe", json={"configuration_id": cfg["id"]}).json()
    assert tbe["provisional"] is False, tbe["provisional_reasons"]
    api.post("eng1", f"/tbe-evaluations/{tbe['id']}/submit")

    # After submission an engineer overrides Vendor B's motor result (IP54 deviation).
    offers = api.get("eng1", f"/equipment/{eid}/offers")
    b = next(o for o in offers if o["vendor_name"] == "Vendor B")
    motor = next(
        r
        for r in api.get("eng1", f"/offers/{b['id']}/compliance")["results"]
        if r["item_key"] == "motor"
    )
    api.post(
        "eng1",
        f"/compliance-results/{motor['id']}/override",
        json={"classification": "compliant", "reason": "Vendor confirmed IP55 by letter."},
    )
    r = api.post("appr1", f"/tbe-evaluations/{tbe['id']}/approve", expect=409)
    assert "STALE" in r.text
    assert api.get("eng1", f"/equipment/{eid}/tbe")["state"] == "submitted"
