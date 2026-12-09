"""Unit alias configuration (``config/units/aliases.yaml``): Pydantic models, loader and lookup.

Lookup never guesses: a spelling is either a known unit entry, a known *ambiguous* spelling,
or unknown.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.engines.types import UnitPolicy

Basis = Literal["gauge", "absolute"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class UnitEntry(_Strict):
    name: str  # display spelling, e.g. "USgpm", "bar g"
    quantity: str
    pint: str
    basis: Basis | None = None
    aliases: list[str]
    # Letter case is part of the unit (SI prefixes: "MPa" mega vs "mPa" milli, "mm" vs "Mm",
    # "MW" vs "mW"). Such spellings match only exactly; a spelling that matches only when case is
    # ignored is reported as ambiguous and never converted (P3, P5).
    case_sensitive: bool = False


class AmbiguousEntry(_Strict):
    spellings: list[str]
    quantity: str
    note: str
    policy: Literal["hp_means"] | None = None
    policy_units: dict[str, str] = Field(default_factory=dict)  # policy value -> unit entry name


class UnitSetDef(_Strict):
    quantity: str
    canonical: str | None  # unit entry name; None for dimensionless


class UnitConfig(_Strict):
    version: str
    assumption: str | None = None
    pint_definitions: list[str] = Field(default_factory=list)
    unit_sets: dict[str, UnitSetDef]
    dimensionless_markers: list[str] = Field(default_factory=list)
    non_unit_words: list[str] = Field(default_factory=list)
    value_prefix_words: list[str] = Field(default_factory=list)
    units: list[UnitEntry]
    ambiguous: list[AmbiguousEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_refs(self) -> UnitConfig:
        names = {u.name for u in self.units}
        if len(names) != len(self.units):
            raise ValueError("duplicate unit entry name in aliases.yaml")
        for key, unit_set in self.unit_sets.items():
            if unit_set.canonical is not None and unit_set.canonical not in names:
                raise ValueError(f"unit set {key}: canonical {unit_set.canonical!r} is not a unit")
        for amb in self.ambiguous:
            for target in amb.policy_units.values():
                if target not in names:
                    raise ValueError(f"ambiguous policy unit {target!r} is not a unit")
        seen: dict[str, str] = {}
        for entry in self.units:
            for alias in entry.aliases:
                key = clean_unit_text(alias)
                if key in seen and seen[key] != entry.name:
                    raise ValueError(f"alias {alias!r} maps to {seen[key]!r} and {entry.name!r}")
                seen[key] = entry.name
        for amb in self.ambiguous:
            for spelling in amb.spellings:
                if clean_unit_text(spelling) in seen:
                    raise ValueError(f"ambiguous spelling {spelling!r} is also a unit alias")
        return self

    def entry(self, name: str) -> UnitEntry:
        for unit in self.units:
            if unit.name == name:
                return unit
        raise KeyError(name)


_WS = re.compile(r"\s+")
_BRACKETS = (("(", ")"), ("[", "]"), ("{", "}"))


def clean_unit_text(text: str) -> str:
    """Collapse whitespace, strip trailing ',;:' and one pair of enclosing brackets."""
    cleaned = _WS.sub(" ", text.strip()).rstrip(",;:").strip()
    for open_b, close_b in _BRACKETS:
        if cleaned.startswith(open_b) and cleaned.endswith(close_b) and len(cleaned) > 2:
            inner = cleaned[1:-1]
            if open_b not in inner and close_b not in inner:
                cleaned = inner.strip()
                break
    return cleaned


@dataclass(frozen=True)
class UnitLookup:
    """Result of looking up a unit spelling."""

    kind: Literal["unit", "ambiguous", "unknown"]
    text: str  # as written
    entry: UnitEntry | None = None
    ambiguous: AmbiguousEntry | None = None

    @property
    def quantity(self) -> str | None:
        if self.entry is not None:
            return self.entry.quantity
        if self.ambiguous is not None:
            return self.ambiguous.quantity
        return None

    @property
    def recognised(self) -> bool:
        return self.kind != "unknown"


class UnitTable:
    """Spelling index built once per config."""

    def __init__(self, config: UnitConfig) -> None:
        self.config = config
        self._exact: dict[str, UnitEntry | AmbiguousEntry] = {}
        folded: dict[str, list[tuple[str, UnitEntry | AmbiguousEntry]]] = {}
        targets: list[tuple[str, UnitEntry | AmbiguousEntry]] = []
        for unit in config.units:
            targets.extend((alias, unit) for alias in unit.aliases)
        for amb in config.ambiguous:
            targets.extend((spelling, amb) for spelling in amb.spellings)
        for spelling, target in targets:
            key = clean_unit_text(spelling)
            self._exact[key] = target
            if len(key) > 1:
                folded.setdefault(key.casefold(), []).append((key, target))
        # Case-insensitive index only where every spelling agrees on the target and no target is
        # case-sensitive. A case-insensitive hit on a case-sensitive spelling ("mPa g" for
        # "MPa g", "Mm" for "mm", "mW" for "MW") is recognised as AMBIGUOUS: never converted.
        self._folded: dict[str, UnitEntry | AmbiguousEntry] = {}
        self._case_mismatch: dict[str, AmbiguousEntry] = {}
        for fkey, hits in folded.items():
            sensitive = [
                (spelling, t) for spelling, t in hits
                if isinstance(t, UnitEntry) and t.case_sensitive
            ]
            if sensitive:
                spellings = sorted({spelling for spelling, _ in hits})
                self._case_mismatch[fkey] = AmbiguousEntry(
                    spellings=spellings,
                    quantity=sensitive[0][1].quantity,
                    note=(
                        f"unit spelling matches {' / '.join(repr(s) for s in spellings)} only "
                        "if letter case is ignored; the case of an SI prefix changes the unit "
                        "(m = milli, M = mega), so it is not converted (P3, DA-015)"
                    ),
                )
            elif all(t is hits[0][1] for _, t in hits):
                self._folded[fkey] = hits[0][1]
        self.non_unit_words = {w.casefold() for w in config.non_unit_words}
        self.value_prefix_words = {w.casefold() for w in config.value_prefix_words}
        self.dimensionless_markers = {clean_unit_text(m) for m in config.dimensionless_markers}

    def lookup(self, text: str) -> UnitLookup:
        key = clean_unit_text(text)
        target = self._exact.get(key)
        if target is None and len(key) > 1:
            target = self._folded.get(key.casefold()) or self._case_mismatch.get(key.casefold())
        if target is None and key.endswith(".") and len(key) > 1:
            # sentence full stop after a unit ("... 16 bar g.")
            found = self.lookup(key[:-1])
            return UnitLookup(
                kind=found.kind, text=text, entry=found.entry, ambiguous=found.ambiguous
            )
        if isinstance(target, UnitEntry):
            return UnitLookup(kind="unit", text=text, entry=target)
        if isinstance(target, AmbiguousEntry):
            return UnitLookup(kind="ambiguous", text=text, ambiguous=target)
        return _unknown(text)

    def resolve_policy(self, found: UnitLookup, policy: UnitPolicy) -> UnitEntry | None:
        """Resolve an ambiguous spelling through the project unit policy (e.g. hp_means)."""
        amb = found.ambiguous
        if amb is None or amb.policy is None:
            return None
        choice = getattr(policy, amb.policy, None)
        if choice is None or choice not in amb.policy_units:
            return None
        return self.config.entry(amb.policy_units[choice])


def _unknown(text: str) -> UnitLookup:
    return UnitLookup(kind="unknown", text=text)


def load_unit_config(config_dir: Path) -> UnitConfig:
    path = Path(config_dir) / "units" / "aliases.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return UnitConfig.model_validate(data)


@lru_cache(maxsize=8)
def _table(config_dir: str) -> UnitTable:
    return UnitTable(load_unit_config(Path(config_dir)))


def unit_table(config_dir: Path) -> UnitTable:
    return _table(str(Path(config_dir).resolve()))
