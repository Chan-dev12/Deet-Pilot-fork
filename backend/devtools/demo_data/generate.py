"""Generate the synthetic P-101 demo dataset (documents, gold JSON, manifest, README).

Usage: ``generate(Path("../datasets/synthetic/v1"))``; the CLI ``python -m app.cli gen-demo-data``
calls this. Output is byte-for-byte deterministic: fixed content, fixed timestamps, no randomness.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.engines.schema import FieldSchema, load_field_schema
from devtools.demo_data.gold import build_mds_gold, build_vendor_gold
from devtools.demo_data.layout import FieldRef
from devtools.demo_data.pdf_writer import write_pdf_lines, write_pdf_scanned, write_pdf_table
from devtools.demo_data.readme import render_readme
from devtools.demo_data.scenario import ResolvedDocument, load_scenario
from devtools.demo_data.xlsx_writer import write_xlsx

BACKEND_DIR = Path(__file__).resolve().parents[2]
SCHEMA_PATH = BACKEND_DIR / "config" / "field_schema" / "centrifugal_pump.v1.yaml"
GOLD_MDS = "gold/p101_mds_expected.json"
GOLD_VENDORS = "gold/vendor_expectations.json"
README = "README.md"
MANIFEST = "manifest.json"

Writer = Callable[[ResolvedDocument, str], tuple[bytes, dict[str, FieldRef]]]
WRITERS: dict[str, Writer] = {
    "xlsx": write_xlsx,
    "pdf_table": write_pdf_table,
    "pdf_lines": write_pdf_lines,
    "pdf_scanned": write_pdf_scanned,
}


def generate(out_dir: Path) -> list[Path]:
    """Write every dataset file under ``out_dir`` and return their paths (manifest last)."""
    scenario = load_scenario()
    schema = load_field_schema(SCHEMA_PATH)
    docs = scenario.resolve()
    validate_labels(docs, schema)

    out_dir = Path(out_dir)
    entries: list[dict[str, Any]] = []
    refs: dict[str, dict[str, FieldRef]] = {}
    written: list[Path] = []
    for doc in docs:
        content, refs[doc.id] = WRITERS[doc.format](doc, scenario.banner)
        written.append(_write(out_dir, doc.path, content))
        entries.append(_doc_entry(doc, docs, content))

    by_id = {d.id: d for d in docs}
    extra_files = [
        (
            GOLD_MDS,
            _json_bytes(build_mds_gold(scenario, schema, by_id, refs)),
            "Expected P-101 MDS: original, normalised and proposed values with source locators.",
        ),
        (
            GOLD_VENDORS,
            _json_bytes(build_vendor_gold(scenario, by_id)),
            "Expected compliance classes, Vendor A clarifications and TBE totals per vendor.",
        ),
        (
            README,
            render_readme(scenario, docs, [GOLD_MDS, GOLD_VENDORS, MANIFEST]).encode("utf-8"),
            "Explains the synthetic dataset, how to regenerate it and the assumptions used.",
        ),
    ]
    for rel_path, content, purpose in extra_files:
        written.append(_write(out_dir, rel_path, content))
        entries.append(
            {
                "path": rel_path,
                "sha256": _sha256(content),
                "bytes": len(content),
                "format": rel_path.rsplit(".", 1)[-1],
                "role": "readme" if rel_path == README else "gold",
                "purpose": purpose,
            }
        )

    manifest = {
        "dataset": scenario.dataset,
        "synthetic": True,
        "notice": scenario.banner,
        "project": scenario.project,
        "equipment_tag": scenario.equipment_tag,
        "generator": "backend/devtools/demo_data (generate.generate)",
        "regenerate": scenario.regenerate_command,
        "fixed_timestamp": scenario.fixed_timestamp,
        "files": sorted(entries, key=lambda e: e["path"]),
    }
    written.append(_write(out_dir, MANIFEST, _json_bytes(manifest)))
    return written


def validate_labels(docs: list[ResolvedDocument], schema: FieldSchema) -> None:
    """A field-bearing label must be an exact synonym of that field and of no other field; any
    other label-like text (headers, sections, 'Project', unlabelled lines) must match no field."""
    owners: dict[str, set[str]] = {}
    for f in schema.fields:
        for label in f.labels:
            owners.setdefault(_norm_label(label), set()).add(f.key)
    for doc in docs:
        labelled: list[tuple[str | None, str]] = [(None, h) for h in doc.header]
        for row in [*doc.preamble, *doc.rows]:
            labelled.append((row.field, row.label or row.section or ""))
        labelled += [(e.field, e.text.split(":", 1)[0]) for e in doc.lines]
        labelled += [(None, text) for text in [doc.title, *doc.notes]]
        for key, label in labelled:
            found = owners.get(_norm_label(label), set())
            expected = {key} if key else set()
            if found != expected:
                raise ValueError(f"{doc.path}: label {label!r} maps to {found}, not {expected}")


def _norm_label(text: str) -> str:
    return text.strip().strip(":").strip().casefold()


def _doc_entry(doc: ResolvedDocument, docs: list[ResolvedDocument], content: bytes) -> dict:
    entry: dict[str, Any] = {
        "path": doc.path,
        "sha256": _sha256(content),
        "bytes": len(content),
        "format": doc.format,
        "role": doc.role,
        "purpose": doc.purpose,
    }
    if doc.vendor:
        entry["vendor"] = doc.vendor
    if doc.variant_of:
        entry["variant_of"] = next(d.path for d in docs if d.id == doc.variant_of)
    if doc.use_with:
        entry["use_with"] = list(doc.use_with)
    if doc.expected_detection:
        entry["expected_detection"] = [e.model_dump() for e in doc.expected_detection]
    return entry


def _json_bytes(data: dict[str, Any]) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _write(out_dir: Path, rel_path: str, content: bytes) -> Path:
    path = out_dir / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path
