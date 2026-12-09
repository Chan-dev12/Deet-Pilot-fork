"""Number tokens and value/unit splitting (pure, Decimal only).

The number regex is boundary aware: it never matches digits inside identifiers such as "P-101" or
"IP55", inside "53B", or a part of "120" ('12'). A decimal comma ("1,5") is not a number here; the
caller reports it as an ambiguous number format.

Grouping that two conventions read differently is not a number either (P3, D28): ONE separator
followed by exactly three digits ("1,500", "1.500", "12,345") is 1500 with a thousands separator but
1.5 with a decimal separator, and a comma after a leading 0 ("0,125") is a decimal comma. Such a
token is marked ``ambiguous_format`` and ``parse_value`` refuses it (-> not_numeric, "ambiguous
number format"). Unambiguous spellings still parse: "1,234.5" (both separators), "1,234,567" (more
than one group), "0.125" (a thousands group never starts with 0), "1234.567" (four leading digits).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from app.engines.units.config import UnitLookup, UnitTable

# The reviewed boundary-aware token regex, plus one extra guard: no token right after
# "<letter or digit>-" (so "P-101" or "100-120" never yield '101' / '120' as a standalone value).
NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9.,])(?<![A-Za-z0-9]-)"
    r"[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![0-9A-Za-z]|[.,]\d)"
)
# a number glued to a following unit ("30kW", "16barg"); accepted only if the suffix is a known unit
GLUED_RE = re.compile(
    r"(?<![A-Za-z0-9.,])(?<![A-Za-z0-9]-)"
    r"(?P<num>[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?P<unit>[A-Za-z°º%µ][^\s|;,]*)"
)
DECIMAL_COMMA_RE = re.compile(r"(?<![\d,])\d+,\d{1,2}(?!\d)|\d+,\d{4,}")
# one separator + exactly three digits ("1,500" / "1.500"), or a comma after a leading 0 ("0,125")
_AMBIGUOUS_GROUPING = re.compile(r"[-+−]?(?:\d{1,3}[.,]\d{3}|0,[\d,]+(?:\.\d+)?)")
_LEADING_ZERO_DECIMAL = re.compile(r"[-+−]?0\.\d{3}")
_UNIT_START = re.compile(r"[A-Za-z°º%µ]")
_MAX_UNIT_WORDS = 4


@dataclass(frozen=True)
class NumberToken:
    text: str  # as written
    value: Decimal
    decimals: int  # decimals written
    start: int
    end: int
    # "1,500" / "1.500": thousands or decimal separator cannot be told apart; ``value`` must not be
    # used (parse_value refuses the token)
    ambiguous_format: bool = False


def is_ambiguous_grouping(token_text: str) -> bool:
    """True for "1,500", "1.500", "-12,345", "0,125"; False for "1,234.5", "1,234,567", "0.125"."""
    return (
        _AMBIGUOUS_GROUPING.fullmatch(token_text) is not None
        and _LEADING_ZERO_DECIMAL.fullmatch(token_text) is None
    )


def token_from_text(text: str, start: int, end: int) -> NumberToken:
    canonical = text.replace(",", "").replace("−", "-")
    decimals = len(canonical.split(".", 1)[1]) if "." in canonical else 0
    return NumberToken(
        text=text, value=Decimal(canonical), decimals=decimals, start=start, end=end,
        ambiguous_format=is_ambiguous_grouping(text),
    )


def find_numbers(text: str) -> list[NumberToken]:
    return [token_from_text(m.group(0), m.start(), m.end()) for m in NUMBER_RE.finditer(text)]


def canonical_number(token_text: str) -> str:
    """'1,234.50' -> '1234.50' (unicode minus -> '-'); used for exact token comparison."""
    return token_text.replace(",", "").replace("−", "-").lstrip("+")


def has_decimal_comma(text: str) -> bool:
    return bool(DECIMAL_COMMA_RE.search(text))


def has_ambiguous_number_format(text: str) -> bool:
    """A decimal comma ("1,5") or grouping read differently by two conventions ("1.500")."""
    if has_decimal_comma(text):
        return True
    if any(token.ambiguous_format for token in find_numbers(text)):
        return True
    return any(is_ambiguous_grouping(m.group("num")) for m in GLUED_RE.finditer(text))


@dataclass(frozen=True)
class UnitSplit:
    """The unit written right after a number."""

    unit_text: str | None  # as written (None when no unit follows)
    lookup: UnitLookup | None  # None when unit_text is None
    end: int  # index in the source text just after the unit (or after the number)


def unit_after(text: str, pos: int, table: UnitTable) -> UnitSplit:
    """Find the unit spelled right after ``pos`` in ``text`` (longest known spelling first).

    Unknown words that look like a unit (start with a letter, '°' or '%') and are not in the
    configured non-unit word list are returned as an *unknown* unit so the caller can report it."""
    rest = text[pos:]
    words = list(re.finditer(r"\S+", rest))
    if not words:
        return UnitSplit(None, None, pos)
    for count in range(min(_MAX_UNIT_WORDS, len(words)), 0, -1):
        span_end = words[count - 1].end()
        candidate = rest[words[0].start() : span_end]
        for trimmed, trim_end in _trim_variants(candidate, span_end):
            found = table.lookup(trimmed)
            if found.recognised:
                return UnitSplit(trimmed, found, pos + trim_end)
    first = words[0].group(0)
    bare = first.rstrip(",;:.)")
    if bare.casefold() in table.non_unit_words or first.casefold() in table.non_unit_words:
        return UnitSplit(None, None, pos)
    if not _UNIT_START.match(bare):
        return UnitSplit(None, None, pos)
    return UnitSplit(bare, table.lookup(bare), pos + words[0].start() + len(bare))


def _trim_variants(candidate: str, span_end: int) -> list[tuple[str, int]]:
    """The candidate itself, then without trailing punctuation (',', ';', ')', '.')."""
    variants = [(candidate, span_end)]
    stripped = candidate.rstrip(",;:")
    if stripped != candidate and stripped:
        variants.append((stripped, span_end - (len(candidate) - len(stripped))))
    if stripped.endswith(")") and stripped.count("(") < stripped.count(")"):
        variants.append((stripped[:-1], span_end - (len(candidate) - len(stripped)) - 1))
    return variants


@dataclass(frozen=True)
class ParsedValue:
    token: NumberToken | None
    unit: UnitSplit | None


def parse_value(text: str, table: UnitTable) -> ParsedValue:
    """First number in ``text`` and the unit written after it (if any)."""
    numbers = find_numbers(text)
    if numbers:
        first = numbers[0]
        if first.ambiguous_format or not prefix_allowed(text[: first.start], table):
            return ParsedValue(None, None)
        return ParsedValue(first, unit_after(text, first.end, table))
    for glued in GLUED_RE.finditer(text):
        unit_text = glued.group("unit")
        found = table.lookup(unit_text)
        if found.recognised and prefix_allowed(text[: glued.start("num")], table):
            token = token_from_text(glued.group("num"), glued.start("num"), glued.end("num"))
            if token.ambiguous_format:
                return ParsedValue(None, None)
            return ParsedValue(token, UnitSplit(unit_text, found, glued.end("unit")))
    return ParsedValue(None, None)


def prefix_allowed(prefix: str, table: UnitTable) -> bool:
    """Only configured qualifier words ("approx.", "max.") may precede the value's number;
    "see note 3" is not the number 3."""
    for word in prefix.split():
        bare = word.strip("()[]:,;")
        if bare and bare.casefold() not in table.value_prefix_words:
            return False
    return True


def quantities_in(text: str, table: UnitTable) -> list[tuple[NumberToken, UnitSplit]]:
    """Every number in ``text`` with the unit written after it (used for multiple-value checks)."""
    return [(token, unit_after(text, token.end, table)) for token in find_numbers(text)]


RANGE_RE = re.compile(
    r"(?<![A-Za-z0-9.,])\d+(?:\.\d+)?\s*(?:-|–|—|to|\.\.\.?|…)\s*\d+(?:\.\d+)?(?![0-9A-Za-z])",
    re.IGNORECASE,
)


def looks_like_range(text: str) -> bool:
    return bool(RANGE_RE.search(text))
