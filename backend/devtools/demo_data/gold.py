"""Gold files: hand-written expected values (scenario) joined with generated locators (layout)."""

from __future__ import annotations

from typing import Any

from app.engines.schema import FieldSchema
from devtools.demo_data.layout import FieldRef
from devtools.demo_data.scenario import GoldField, GoldSource, ResolvedDocument, Scenario

TEXT_TYPES = {"text", "designation", "expression"}
PDS_XLSX_ROLE_PAIR = ("pds", "xlsx")


def _check_source(doc: ResolvedDocument, key: str, src: GoldSource, ref: FieldRef) -> None:
    """The hand-written original must be exactly what the generated document contains."""
    if doc.format in ("xlsx", "pdf_table"):
        row = next(r for r in [*doc.preamble, *doc.rows] if r.field == key)
        ok = row.value == src.original_value and row.unit == src.original_unit
    else:
        expected = src.original_value + (f" {src.original_unit}" if src.original_unit else "")
        ok = ref.quote.split(":", 1)[-1].strip().startswith(expected)
    if not ok:
        raise ValueError(f"gold {key}: {src} does not match {doc.path} ({ref.quote!r})")


def _ref(
    refs: dict[str, dict[str, FieldRef]], docs: dict[str, ResolvedDocument], doc_id: str, key: str
) -> tuple[ResolvedDocument, FieldRef]:
    doc = docs[doc_id]
    if key not in refs[doc_id]:
        raise ValueError(f"gold {key}: no row for this field in {doc.path}")
    return doc, refs[doc_id][key]


def build_mds_gold(
    scenario: Scenario,
    schema: FieldSchema,
    docs: dict[str, ResolvedDocument],
    refs: dict[str, dict[str, FieldRef]],
) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for key, gold in scenario.gold.mds.items():
        fields[key] = _field_entry(key, gold, schema, docs, refs)
    covered = set(fields)
    missing = [f.key for f in schema.mds_fields() if f.required and f.key not in covered]
    if missing:
        raise ValueError(f"gold MDS misses required fields: {missing}")
    return {
        "synthetic": True,
        "notice": scenario.banner,
        "dataset": scenario.dataset,
        "project": scenario.project,
        "equipment_tag": scenario.equipment_tag,
        "field_schema": f"{schema.schema_key} v{schema.version}",
        "description": (
            "Expected P-101 MDS content before and after the engineer accepts the DRV-FLOW-001 "
            "proposal. Originals are verbatim; 'source' is the primary source; 'pdf_demo_source' "
            "is the same value in inputs/PDS_P-101.pdf; 'corroborating_sources' agree (DA-008)."
        ),
        "demo_assumptions": {
            "DA-001": "Rated flow rounded to 0 dp, ROUND_HALF_UP (DRV-FLOW-001).",
            "DA-002": "Casing material ASTM A216 Gr. WCB, carried in MaterialSpec_P-101.pdf.",
            "DA-011": "All synthetic P-101 process values not given in the deck.",
        },
        "fields": fields,
    }


def _field_entry(
    key: str,
    gold: GoldField,
    schema: FieldSchema,
    docs: dict[str, ResolvedDocument],
    refs: dict[str, dict[str, FieldRef]],
) -> dict[str, Any]:
    field = schema.field(key)
    primary = gold.sources[0]
    doc, ref = _ref(refs, docs, primary.doc, key)
    _check_source(doc, key, primary, ref)
    original = primary.original_value
    if primary.original_unit:
        original += f" {primary.original_unit}"
    entry: dict[str, Any] = {
        "display_name": field.name,
        "group": field.group,
        "value_type": field.value_type,
        "required": field.required,
        "original_value": primary.original_value,
        "original_unit": primary.original_unit,
        "expected_original": original,
    }
    if gold.pressure_basis:
        entry["pressure_basis"] = gold.pressure_basis
    if gold.normalised_value is not None:
        entry["normalised_value"] = gold.normalised_value
        entry["normalised_unit"] = gold.normalised_unit
        entry["normalised"] = f"{gold.normalised_value} {gold.normalised_unit}"
    if gold.proposed_mds_display is not None:
        entry["proposed_mds_display"] = gold.proposed_mds_display
    if gold.derivation is not None:
        entry["derivation"] = gold.derivation
    if field.value_type in TEXT_TYPES:
        entry["expected_text_value"] = gold.expected_text_value or primary.original_value
    if gold.expression_multiplier is not None:
        entry["expression_multiplier"] = gold.expression_multiplier
    entry["source"] = ref.as_json(doc.file_name)
    if (doc.role, doc.format) == PDS_XLSX_ROLE_PAIR:
        pdf_ids = [d for d, v in docs.items() if v.role == "pds" and v.format == "pdf_table"]
        for pdf_id in pdf_ids:
            if key in refs[pdf_id] and docs[pdf_id].variant_of is None:
                entry["pdf_demo_source"] = refs[pdf_id][key].as_json(docs[pdf_id].file_name)
    corroborating = []
    for doc_id in gold.corroborated_by:
        other_doc, other_ref = _ref(refs, docs, doc_id, key)
        corroborating.append({**other_ref.as_json(other_doc.file_name), "agrees_with_source": True})
    entry["corroborating_sources"] = corroborating
    entry["demo_assumptions"] = sorted({*gold.demo_assumptions, "DA-011"})
    return entry


def build_vendor_gold(scenario: Scenario, docs: dict[str, ResolvedDocument]) -> dict[str, Any]:
    vg = scenario.gold.vendors
    vendors: dict[str, Any] = {}
    for name, v in vg.by_vendor.items():
        if len(v.classes) != len(vg.items):
            raise ValueError(f"vendor {name}: {len(v.classes)} classes for {len(vg.items)} items")
        if v.clarifications and len(v.clarifications) != len(vg.items):
            raise ValueError(f"vendor {name}: clarifications must cover every item")
        entry: dict[str, Any] = {
            "document": docs[v.doc].path,
            "classes_in_order": list(v.classes),
            "classes": dict(zip(vg.items, v.classes, strict=True)),
            "proposed_deviations": [
                {"item": item, "proposed_severity": vg.proposed_severity_by_item[item]}
                for item, cls in zip(vg.items, v.classes, strict=True)
                if cls == "deviating"
            ],
        }
        if v.clarifications:
            entry["clarifications"] = dict(zip(vg.items, v.clarifications, strict=True))
        if v.flow_explanation:
            entry["flow_explanation"] = v.flow_explanation
        if v.flow_rule_text:
            entry["flow_rule_text"] = v.flow_rule_text
        entry["tbe_scores"] = dict(v.tbe)
        vendors[name] = entry
    return {
        "synthetic": True,
        "notice": scenario.banner,
        "equipment_tag": scenario.equipment_tag,
        "description": (
            "Expected compliance classes per deck item, Vendor A's exact clarification texts, and "
            "TBE scores with the default configuration when every result and every proposed "
            "severity is confirmed as proposed. Technical evaluation only — not a commercial "
            "selection. Scores stay Provisional and unranked until confirmed (P13)."
        ),
        "items": list(vg.items),
        "tbe_config": vg.tbe_config.model_dump(),
        "proposed_severity_by_item": dict(vg.proposed_severity_by_item),
        "vendors": vendors,
    }
