"""MDS helpers: candidate selection and content hashing. Owner: build agent A2."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from app.engines.mds.display import value_display
from app.engines.types import DocumentRole, ExtractedCandidate

__all__ = ["choose_candidate", "content_sha256", "value_display"]

# Lower rank wins. vendor_offer is never an MDS source; it ranks last if it is ever passed.
_ROLE_RANK: dict[str, int] = {
    "pds": 0,
    "project_spec": 1,
    "material_spec": 2,
    "other": 3,
    "vendor_offer": 4,
}


def choose_candidate(options: list[tuple[ExtractedCandidate, DocumentRole]]) -> int | None:
    """Index of the candidate to show for a field that has NO open conflict.

    Prefer document role pds > project_spec > material_spec > other, then higher confidence,
    then first. None if empty.
    """
    if not options:
        return None
    ranked = sorted(
        range(len(options)),
        key=lambda i: (
            _ROLE_RANK.get(options[i][1], len(_ROLE_RANK)),
            -options[i][0].confidence,
            i,
        ),
    )
    return ranked[0]


def _json_default(value: object) -> str:
    if isinstance(value, Decimal | UUID):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    raise TypeError(f"content_sha256: unsupported value type {type(value).__name__}")


def content_sha256(field_values: list[dict]) -> str:
    """Stable sha256 over the MDS content.

    Sorted by field_key; canonical JSON (sorted keys, UTF-8, Decimal as str) of the given dicts.
    """
    ordered = sorted(field_values, key=lambda item: str(item.get("field_key", "")))
    canonical = json.dumps(
        ordered,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        default=_json_default,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
