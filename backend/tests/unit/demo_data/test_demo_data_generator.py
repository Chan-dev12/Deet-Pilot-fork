"""Synthetic demo dataset generator: determinism, exact anchors, readable PDFs, manifest, gold."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import openpyxl
import pdfplumber
import pytest

from app.engines.formatting import round_half_up, to_store
from devtools.demo_data.generate import generate, validate_labels
from devtools.demo_data.scenario import load_scenario

BANNER = "SYNTHETIC – generated demonstration data (DataSheet Pilot)"


@pytest.fixture(scope="module")
def out_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("demo_data_a")
    generate(path)
    return path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _files(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): _sha256(p) for p in root.rglob("*") if p.is_file()}


def _pdf_lines(path: Path) -> list[str]:
    with pdfplumber.open(path) as pdf:
        return [line for page in pdf.pages for line in (page.extract_text() or "").splitlines()]


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_generation_is_deterministic(out_dir: Path, tmp_path: Path) -> None:
    second = tmp_path / "again"
    returned = generate(second)
    assert _files(out_dir) == _files(second)
    assert {p.relative_to(second).as_posix() for p in returned} == set(_files(second))


def test_expected_files_exist(out_dir: Path) -> None:
    expected = {
        "inputs/PDS_P-101.xlsx",
        "inputs/PDS_P-101.pdf",
        "inputs/ProjectSpec_P-101.pdf",
        "inputs/MaterialSpec_P-101.pdf",
        "offers/VendorA_Offer_P-101.pdf",
        "offers/VendorB_Offer_P-101.xlsx",
        "offers/VendorC_Offer_P-101.pdf",
        "offers/VendorD_Offer_P-101.pdf",
        "variants/PDS_P-101_conflict_ProjectSpec.pdf",
        "variants/PDS_P-101_missing.xlsx",
        "variants/PDS_P-101_ambiguous_units.xlsx",
        "variants/PDS_P-101_unit_swap.xlsx",
        "variants/PDS_P-101_scanned.pdf",
        "gold/p101_mds_expected.json",
        "gold/vendor_expectations.json",
        "manifest.json",
        "README.md",
    }
    assert set(_files(out_dir)) == expected


def test_pds_xlsx_row_14_is_rated_flow(out_dir: Path) -> None:
    wb = openpyxl.load_workbook(out_dir / "inputs/PDS_P-101.xlsx")
    ws = wb["Sheet1"]
    assert ws["B14"].value == "Rated flow"
    assert ws["C14"].value == 528 and isinstance(ws["C14"].value, int)
    assert ws["D14"].value == "USgpm"
    assert ws["A1"].value == "PROCESS DATA SHEET – CENTRIFUGAL PUMP"
    assert ws["A2"].value == BANNER
    labels = {str(c.value).casefold() for c in ws["B"] if c.value is not None}
    assert "casing material" not in labels and "hydrostatic test" not in labels
    assert wb.properties.created.isoformat() == "2026-01-01T00:00:00"
    assert wb.properties.modified.isoformat() == "2026-01-01T00:00:00"


@pytest.mark.parametrize(
    ("rel_path", "expected_lines"),
    [
        (
            "inputs/ProjectSpec_P-101.pdf",
            [
                "Hydrostatic test: 1.5 × MAWP",
                "Rated flow: 120 m³/h",
                "Design pressure: 16 bar g",
                "Performance test: witnessed",
            ],
        ),
        (
            "inputs/MaterialSpec_P-101.pdf",
            [
                "DEMONSTRATION ASSUMPTION DA-002 – SYNTHETIC",
                "Casing material: ASTM A216 Gr. WCB",
                "Impeller material: ASTM A487 Gr. CA6NM",
                "Shaft material: AISI 4140",
            ],
        ),
        (
            "offers/VendorA_Offer_P-101.pdf",
            [
                "Rated flow: 115 m³/h at rated head",
                "Differential head: 85 m",
                "Rated speed: 2950 rpm",
                "NPSH required: 4.2 m",
                "Seal plan: API Plan 53A",
                "Casing design: radially split",
                "Hydrostatic test: as per manufacturer's standard",
                "Motor rated power: 30 kW",
                "Motor enclosure: IP55",
            ],
        ),
        (
            "offers/VendorD_Offer_P-101.pdf",
            [
                "Rated flow: 120 m³/h approx.",
                "Seal plan: Plan 53B or equivalent",
                "Casing material: cast steel",
                "Hydrostatic test: 1.5 × MAWP",
                "Motor rated power: 30 kW",
                "Motor enclosure: IP55",
            ],
        ),
        ("variants/PDS_P-101_conflict_ProjectSpec.pdf", ["Design pressure: 18 bar g"]),
    ],
)
def test_text_pdfs_contain_expected_lines(
    out_dir: Path, rel_path: str, expected_lines: list[str]
) -> None:
    lines = _pdf_lines(out_dir / rel_path)
    for expected in expected_lines:
        assert expected in lines, f"{expected!r} not in {rel_path}"
    assert BANNER in lines


def test_material_spec_page_is_headed_as_demo_assumption(out_dir: Path) -> None:
    lines = _pdf_lines(out_dir / "inputs/MaterialSpec_P-101.pdf")
    assert lines.index("DEMONSTRATION ASSUMPTION DA-002 – SYNTHETIC") < lines.index(
        "Casing material: ASTM A216 Gr. WCB"
    )
    assert any("not mentor-approved" in line for line in lines)


def test_vendor_a_states_no_casing_material(out_dir: Path) -> None:
    lines = _pdf_lines(out_dir / "offers/VendorA_Offer_P-101.pdf")
    assert any("casing" in line.casefold() for line in lines)
    assert not [ln for ln in lines if "casing" in ln.casefold() and "material" in ln.casefold()]


def test_conflict_variant_keeps_other_lines(out_dir: Path) -> None:
    lines = _pdf_lines(out_dir / "variants/PDS_P-101_conflict_ProjectSpec.pdf")
    assert "Design pressure: 16 bar g" not in lines
    assert "Hydrostatic test: 1.5 × MAWP" in lines


def test_table_pdfs_have_ruled_tables(out_dir: Path) -> None:
    with pdfplumber.open(out_dir / "inputs/PDS_P-101.pdf") as pdf:
        table = pdf.pages[0].extract_tables()[0]
    assert table[0] == ["Parameter", "Value", "Unit"]
    assert ["Rated flow", "528", "USgpm"] in table
    assert ["Seal plan", "API 682 Plan 53B", ""] in table
    with pdfplumber.open(out_dir / "offers/VendorC_Offer_P-101.pdf") as pdf:
        page = pdf.pages[0]
        table = page.extract_tables()[0]
        text = page.extract_text()
    assert ["Rated flow", "530", "USgpm"] in table
    assert ["Casing material", "ASTM A351 Gr. CF8M", ""] in table
    assert ["Hydrotest pressure", "30", "bar g"] in table
    assert "MAWP" not in text.upper()


def test_vendor_b_xlsx_rows(out_dir: Path) -> None:
    ws = openpyxl.load_workbook(out_dir / "offers/VendorB_Offer_P-101.xlsx").active
    rows = {r[1]: (r[2], r[3]) for r in ws.iter_rows(values_only=True) if r[1]}
    assert rows["Rated flow"] == (120, "m³/h")
    assert rows["Seal plan"] == ("Plan 53B", None)
    assert rows["Casing material"] == ("ASTM A216 Gr. WCB", None)
    assert rows["Hydrostatic test"] == ("1.5 × MAWP", None)
    assert rows["Motor rated power"] == (30, "kW")
    assert rows["Motor enclosure"] == ("IP54", None)
    assert "Rated speed" in rows and "Efficiency" in rows


def _label_rows(path: Path) -> dict[str, tuple[object, object]]:
    ws = openpyxl.load_workbook(path)["Sheet1"]
    return {r[1]: (r[2], r[3]) for r in ws.iter_rows(values_only=True) if r[1]}


def test_xlsx_variants(out_dir: Path) -> None:
    missing = _label_rows(out_dir / "variants/PDS_P-101_missing.xlsx")
    assert "Seal plan" not in missing and "Seal type" in missing
    ws = openpyxl.load_workbook(out_dir / "variants/PDS_P-101_missing.xlsx")["Sheet1"]
    assert (ws["B14"].value, ws["C14"].value, ws["D14"].value) == ("Rated flow", 528, "USgpm")

    ambiguous = _label_rows(out_dir / "variants/PDS_P-101_ambiguous_units.xlsx")
    assert ambiguous["Rated flow"] == (528, "gpm")
    assert ambiguous["Discharge pressure"] == (Decimal("9.5"), "bar")

    swapped = _label_rows(out_dir / "variants/PDS_P-101_unit_swap.xlsx")
    assert swapped["Viscosity"] == (5, "cSt")


def test_scanned_variant_has_no_text_layer(out_dir: Path) -> None:
    with pdfplumber.open(out_dir / "variants/PDS_P-101_scanned.pdf") as pdf:
        assert len(pdf.pages) == 1
        page = pdf.pages[0]
        assert page.chars == []
        assert (page.extract_text() or "") == ""
        assert len(page.images) == 1
        assert "SYNTHETIC" in pdf.metadata.get("Subject", "")


def test_every_text_file_is_marked_synthetic(out_dir: Path) -> None:
    for path in out_dir.rglob("*"):
        if path.suffix == ".pdf" and "scanned" not in path.name:
            assert BANNER in _pdf_lines(path), path
        elif path.suffix == ".xlsx":
            values = [c.value for row in openpyxl.load_workbook(path).active for c in row]
            assert BANNER in values, path
        elif path.suffix in (".json", ".md"):
            assert BANNER in path.read_text(encoding="utf-8"), path


def test_manifest_hashes_match(out_dir: Path) -> None:
    manifest = _json(out_dir / "manifest.json")
    assert manifest["synthetic"] is True
    listed = {entry["path"]: entry for entry in manifest["files"]}
    on_disk = _files(out_dir)
    on_disk.pop("manifest.json")
    assert set(listed) == set(on_disk)
    for rel_path, digest in on_disk.items():
        assert listed[rel_path]["sha256"] == digest, rel_path
        assert listed[rel_path]["purpose"]
    mechanisms = {
        e["path"]: [d["mechanism"] for d in e.get("expected_detection", [])]
        for e in manifest["files"]
        if e["path"].startswith("variants/")
    }
    assert mechanisms == {
        "variants/PDS_P-101_conflict_ProjectSpec.pdf": ["conflict_detection"],
        "variants/PDS_P-101_missing.xlsx": ["missing_required_detection"],
        "variants/PDS_P-101_ambiguous_units.xlsx": ["ambiguous_unit", "ambiguous_pressure_basis"],
        "variants/PDS_P-101_unit_swap.xlsx": ["incompatible_unit"],
        "variants/PDS_P-101_scanned.pdf": ["scanned_page"],
    }


def test_gold_mds_anchors(out_dir: Path) -> None:
    gold = _json(out_dir / "gold/p101_mds_expected.json")["fields"]
    flow = gold["rated_flow"]
    assert flow["expected_original"] == "528 USgpm"
    assert flow["normalised"] == "119.921845317 m³/h"
    assert flow["proposed_mds_display"] == "120 m³/h"
    assert flow["derivation"]["rule_id"] == "DRV-FLOW-001"
    assert flow["derivation"]["assumption"] == "DA-001"
    assert flow["source"]["display_ref"] == "PDS_P-101.xlsx Sheet1!C14"
    assert flow["corroborating_sources"][0]["document"] == "ProjectSpec_P-101.pdf"
    casing = gold["casing_material"]
    assert casing["expected_text_value"] == "ASTM A216 Gr. WCB"
    assert casing["source"]["document"] == "MaterialSpec_P-101.pdf"
    assert "DA-002" in casing["demo_assumptions"]
    hydro = gold["hydrotest_requirement"]
    assert hydro["expected_text_value"] == "1.5 × MAWP"
    assert hydro["expression_multiplier"] == "1.5"
    assert hydro["source"]["document"] == "ProjectSpec_P-101.pdf"
    assert gold["seal_plan"]["expected_text_value"] == "Plan 53B"
    assert gold["motor_enclosure_ip"]["expected_text_value"] == "IP55"


def test_gold_flow_numbers_are_hand_checkable() -> None:
    """Independent of product Pint code: the decision-log anchors (§5) hold in Decimal."""
    gold = load_scenario().gold.mds["rated_flow"]
    full = to_store(Decimal("528") * Decimal("0.22712470704"))
    assert str(full) == gold.normalised_value == "119.921845317"
    assert f"{round_half_up(full, 0)} m³/h" == gold.proposed_mds_display


def _locator_value(out_dir: Path, src: dict) -> str:
    path = next(out_dir.rglob(src["document"]))
    kind = src["extraction_method"]
    if kind == "excel_cell":
        ws = openpyxl.load_workbook(path)[src["sheet"]]
        return str(ws[src["cell"]].value)
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[src["page"] - 1]
        if kind == "pdf_table_cell":
            table = page.extract_tables()[src["table_index"]]
            return table[src["row_index"]][src["col_index"]]
        line = (page.extract_text() or "").splitlines()[src["line_index"]]
        assert line == src["quote"]
        return line


def test_gold_locators_point_at_the_values(out_dir: Path) -> None:
    fields = _json(out_dir / "gold/p101_mds_expected.json")["fields"]
    for key, entry in fields.items():
        sources = [entry["source"], *entry["corroborating_sources"]]
        if "pdf_demo_source" in entry:
            sources.append(entry["pdf_demo_source"])
        for src in sources:
            found = _locator_value(out_dir, src)
            if src is entry["source"] or src is entry.get("pdf_demo_source"):
                assert entry["original_value"] in found, (key, src["display_ref"], found)


def _tbe(classes: list[str], items: list[str], vg: dict) -> dict[str, str]:
    """Hand formula (D16, DA-010), independent of the product TBE engine."""
    cfg = vg["tbe_config"]
    sev_w = {k: Decimal(v) for k, v in cfg["severity_weights"].items()}
    credit = {k: Decimal(v) for k, v in cfg["completeness_credit"].items()}
    w = Decimal(cfg["item_importance"])
    total_w = w * len(classes)
    tc = 100 * sum(w for c in classes if c == "compliant") / total_w
    dev = sum(
        w * sev_w[vg["proposed_severity_by_item"][item]]
        for item, c in zip(items, classes, strict=True)
        if c == "deviating"
    )
    ds = 100 * (1 - dev / total_w)
    co = 100 * sum(w * credit[c] for c in classes) / total_w
    weights = {k: Decimal(v) for k, v in cfg["weights"].items()}
    total = (
        weights["technical_compliance"] * tc
        + weights["deviation"] * ds
        + weights["completeness"] * co
    ) / 100
    q = Decimal("0.01")
    return {
        "technical_compliance": str(tc.quantize(q)),
        "deviation": str(ds.quantize(q)),
        "completeness": str(co.quantize(q)),
        "total": str(total.quantize(q)),
    }


def test_vendor_gold(out_dir: Path) -> None:
    vg = _json(out_dir / "gold/vendor_expectations.json")
    items = vg["items"]
    assert items == ["rated_flow", "seal_plan", "casing_material", "hydrotest", "motor"]
    expected_classes = {
        "A": ["deviating", "deviating", "missing", "unclear", "compliant"],
        "B": ["compliant", "compliant", "compliant", "compliant", "deviating"],
        "C": ["compliant", "compliant", "deviating", "unclear", "compliant"],
        "D": ["unclear", "unclear", "unclear", "compliant", "compliant"],
    }
    totals = {"A": "46.80", "B": "88.20", "C": "74.40", "D": "64.00"}
    for name, classes in expected_classes.items():
        vendor = vg["vendors"][name]
        assert vendor["classes_in_order"] == classes
        assert vendor["tbe_scores"]["total"] == totals[name]
        assert _tbe(classes, items, vg) == vendor["tbe_scores"]
    a = vg["vendors"]["A"]
    assert list(a["clarifications"].values()) == [
        "Please confirm 120 m³/h at rated head or submit a revised performance curve.",
        "Please confirm Plan 53B can be supplied, or justify Plan 53A.",
        "Please state the casing material and grade offered.",
        "Please state the hydrotest pressure in bar g.",
        "No clarification needed.",
    ]
    assert a["flow_explanation"] == "Vendor flow is 4.17% below the required rated flow"
    short = (Decimal(120) - Decimal(115)) / Decimal(120) * 100
    assert f"{round_half_up(short, 2)}%" in a["flow_explanation"]


def test_readme_documents_regeneration(out_dir: Path) -> None:
    readme = (out_dir / "README.md").read_text(encoding="utf-8")
    assert "backend/.venv/Scripts/python -m app.cli gen-demo-data" in readme
    assert "DA-002" in readme and "DA-011" in readme


def test_wrong_label_is_rejected() -> None:
    from app.engines.schema import load_field_schema
    from devtools.demo_data.generate import SCHEMA_PATH

    schema = load_field_schema(SCHEMA_PATH)
    doc = next(d for d in load_scenario().resolve() if d.id == "pds_xlsx")
    bad_rows = [
        r.model_copy(update={"label": "Flow"}) if r.field == "rated_flow" else r for r in doc.rows
    ]
    with pytest.raises(ValueError, match="Flow"):
        validate_labels([doc.model_copy(update={"rows": bad_rows})], schema)
