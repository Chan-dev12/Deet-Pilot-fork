"""Word-bounded, case-insensitive phrase matching (lexicons, predicates, material aliases)."""

from __future__ import annotations

import re
from functools import lru_cache

from app.engines.compliance.config import EvidencePredicate

_LETTER = r"[^\W\d_]"  # a letter (any script)
_ALNUM = r"[^\W_]"  # a letter or digit
_QUOTES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "´": "'"})


def clean(text: str) -> str:
    """Normalise typographic apostrophes so "manufacturer’s" matches "manufacturer's"."""
    return text.translate(_QUOTES)


@lru_cache(maxsize=2048)
def phrase_regex(phrase: str, alnum_boundary: bool = False) -> re.Pattern[str]:
    """A phrase not directly preceded/followed by a letter (or letter/digit); spaces match any
    run of whitespace (a hyphen in the phrase also matches a space)."""
    parts = clean(phrase).split()
    body = r"\s+".join(re.escape(part).replace(r"\-", r"[\s\-]*") for part in parts)
    edge = _ALNUM if alnum_boundary else _LETTER
    return re.compile(rf"(?<!{edge}){body}(?!{edge})", re.IGNORECASE)


def contains(text: str, phrase: str, alnum_boundary: bool = False) -> bool:
    return phrase_regex(phrase, alnum_boundary).search(clean(text)) is not None


def find_phrases(texts: list[str], phrases: list[str]) -> list[str]:
    """Configured phrases found in any of the texts (config order, no duplicates)."""
    return [p for p in phrases if any(contains(t, p) for t in texts)]


def matches_predicate(text: str, predicate: EvidencePredicate) -> bool:
    """Subject AND attribute keyword in the same text (empty attributes: subject alone)."""
    if not any(contains(text, s) for s in predicate.subjects):
        return False
    return not predicate.attributes or any(contains(text, a) for a in predicate.attributes)


def is_blanket(text: str, blanket_phrases: list[str]) -> bool:
    return any(contains(text, p) for p in blanket_phrases)
