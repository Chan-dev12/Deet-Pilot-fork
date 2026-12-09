"""normalise_quantity / convert: Pint + Decimal, never guessing (D9, DA-015)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from app.engines.formatting import display_unit, plain, to_store
from app.engines.schema import FieldDef
from app.engines.types import ConversionRecord, NormalisedQuantity, UnitPolicy
from app.engines.units.config import UnitEntry, UnitLookup, UnitSetDef, unit_table
from app.engines.units.parsing import has_ambiguous_number_format, parse_value
from app.engines.units.registry import PINT_VERSION, pint_convert

OFFSET_QUANTITIES = frozenset({"temperature"})


class UnitConversionError(ValueError):
    """Raised by ``convert`` for unknown, ambiguous or incompatible unit spellings."""


def _result(
    status: str, original_value: str, original_unit: str | None, **kw
) -> NormalisedQuantity:
    return NormalisedQuantity(
        status=status, original_value=original_value, original_unit=original_unit, **kw
    )


def normalise_quantity(
    value_text: str, unit_text: str | None, field: FieldDef, policy: UnitPolicy, config_dir: Path
) -> NormalisedQuantity:
    """Parse a verbatim value (and optional verbatim unit) for a quantity field.

    ``original_value`` is the number exactly as written ("1,234.5"); when no number can be read
    it is the whole value text. ``original_unit`` is the unit as written (given, or split from
    the value)."""
    table = unit_table(config_dir)
    if not field.unit_set or field.unit_set not in table.config.unit_sets:
        raise ValueError(f"field {field.key}: unknown unit set {field.unit_set!r}")
    unit_set = table.config.unit_sets[field.unit_set]
    text = value_text.strip()
    given_unit = unit_text.strip() if unit_text and unit_text.strip() else None

    parsed = parse_value(text, table)
    if parsed.token is None:
        note = "ambiguous number format" if has_ambiguous_number_format(text) else "no number found"
        return _result("not_numeric", text, given_unit, note=note)
    token = parsed.token
    base = {"value": token.value, "stated_decimals": token.decimals}

    if given_unit is not None:
        found: UnitLookup | None = table.lookup(given_unit)
        written_unit: str | None = given_unit
    elif parsed.unit is not None and parsed.unit.unit_text is not None:
        found, written_unit = parsed.unit.lookup, parsed.unit.unit_text
    else:
        found, written_unit = None, None

    if unit_set.quantity == "dimensionless":
        return _dimensionless(token.text, written_unit, found, table.dimensionless_markers, base)

    basis_if_unknown = _basis_without_unit(field)
    if found is None:
        return _result(
            "ambiguous", token.text, None, pressure_basis=basis_if_unknown, note="unit missing",
            **base,
        )
    if found.kind == "unknown":
        return _result(
            "unknown_unit", token.text, written_unit, pressure_basis=basis_if_unknown,
            note=f"unit '{written_unit}' is not a recognised spelling", **base,
        )
    entry: UnitEntry | None = found.entry
    policy_note: str | None = None
    if found.kind == "ambiguous":
        entry = table.resolve_policy(found, policy)
        if entry is None:
            assert found.ambiguous is not None
            return _result(
                "ambiguous", token.text, written_unit, pressure_basis=basis_if_unknown,
                note=found.ambiguous.note, **base,
            )
        assert found.ambiguous is not None and found.ambiguous.policy is not None
        choice = getattr(policy, found.ambiguous.policy)
        policy_note = (
            f"'{written_unit}' read as {entry.name} per project unit policy "
            f"({found.ambiguous.policy}={choice})"
        )
    assert entry is not None
    if entry.quantity != unit_set.quantity:
        return _result(
            "incompatible", token.text, written_unit,
            note=f"unit '{written_unit}' measures {entry.quantity}, field expects {field.unit_set}",
            **base,
        )

    basis, basis_status, basis_note = _pressure_basis(field, entry)
    if basis_status != "ok":
        return _result(
            basis_status, token.text, written_unit, pressure_basis=basis, note=basis_note, **base
        )

    assert unit_set.canonical is not None
    canonical = table.config.entry(unit_set.canonical)
    record = conversion_record(token.value, written_unit or entry.name, entry, canonical, basis,
                               config_dir)
    notes = "; ".join(n for n in (policy_note, basis_note) if n) or None
    return _result(
        "ok", token.text, written_unit, normalised_value=record.result_full,
        normalised_unit=canonical.name, pressure_basis=basis, conversion=record, note=notes, **base,
    )


def _dimensionless(
    number_text: str, written_unit: str | None, found: UnitLookup | None, markers: set[str],
    base: dict,
) -> NormalisedQuantity:
    if written_unit is None or written_unit.strip() in markers:
        return _result("ok", number_text, written_unit, normalised_value=to_store(base["value"]),
                       **base)
    status = "unknown_unit" if found is None or found.kind == "unknown" else "incompatible"
    return _result(status, number_text, written_unit,
                   note=f"unit '{written_unit}' given for a dimensionless field", **base)


def _basis_without_unit(field: FieldDef) -> str | None:
    if field.unit_set != "PRESSURE":
        return None
    return "differential" if field.pressure_basis == "differential" else "unspecified"


def _pressure_basis(field: FieldDef, entry: UnitEntry) -> tuple[str | None, str, str | None]:
    """(pressure_basis, status, note) for a pressure unit on this field."""
    if entry.quantity != "pressure":
        return None, "ok", None
    field_basis = field.pressure_basis
    if field_basis == "differential":
        note = (
            f"basis marker of '{entry.name}' ignored on a differential field"
            if entry.basis
            else None
        )
        return "differential", "ok", note
    if field_basis is None:
        return entry.basis or "unspecified", "ok", None
    if entry.basis is None:
        return (
            "unspecified", "ambiguous",
            f"pressure basis not stated (field is {field_basis}); not converted",
        )
    if entry.basis != field_basis:
        return (
            entry.basis, "incompatible",
            f"basis mismatch: field is {field_basis}, unit '{entry.name}' is {entry.basis}",
        )
    return entry.basis, "ok", None


def conversion_record(
    value: Decimal, written_unit: str, entry: UnitEntry, target: UnitEntry, basis: str | None,
    config_dir: Path,
) -> ConversionRecord:
    """Convert ``value`` from ``entry`` to ``target`` and describe the factor used."""
    shown_target = display_unit(target.name, basis if basis in ("gauge", "absolute") else None)
    if entry.pint == target.pint:
        return ConversionRecord(
            from_value=value, from_unit=written_unit, to_unit=target.name,
            factor_text=f"1 {entry.name} = 1 {shown_target}", method="identity",
            pint_version=PINT_VERSION, result_full=to_store(value),
        )
    result = to_store(pint_convert(value, entry.pint, target.pint, config_dir))
    if entry.quantity in OFFSET_QUANTITIES:
        zero_raw = pint_convert(Decimal(0), entry.pint, target.pint, config_dir)
        slope = to_store(pint_convert(Decimal(1), entry.pint, target.pint, config_dir) - zero_raw)
        zero = to_store(zero_raw)
        factor_text = (
            f"Δ1 {entry.name} = {plain(slope)} {shown_target}; "
            f"0 {entry.name} = {plain(zero)} {shown_target}"
        )
        method = "pint_offset"
    else:
        factor = to_store(pint_convert(Decimal(1), entry.pint, target.pint, config_dir))
        factor_text = f"1 {entry.name} = {plain(factor)} {shown_target}"
        method = "pint_factor"
    return ConversionRecord(
        from_value=value, from_unit=written_unit, to_unit=target.name, factor_text=factor_text,
        method=method, pint_version=PINT_VERSION, result_full=result,
    )


def _resolve_for_convert(text: str, config_dir: Path) -> UnitEntry:
    found = unit_table(config_dir).lookup(text)
    if found.kind == "ambiguous":
        assert found.ambiguous is not None
        raise UnitConversionError(f"'{text}' is ambiguous: {found.ambiguous.note}")
    if found.entry is None:
        raise UnitConversionError(f"'{text}' is not a recognised unit spelling")
    return found.entry


def convert(value: Decimal, from_unit: str, to_unit: str, config_dir: Path) -> Decimal:
    """Convert between alias spellings of the same quantity; pressure only within the same basis.

    Returns the result at 12 significant digits, ROUND_HALF_EVEN (D4)."""
    source = _resolve_for_convert(from_unit, config_dir)
    target = _resolve_for_convert(to_unit, config_dir)
    if source.quantity != target.quantity:
        raise UnitConversionError(
            f"cannot convert {source.quantity} ('{from_unit}') to {target.quantity} ('{to_unit}')"
        )
    if source.quantity == "pressure" and source.basis != target.basis:
        raise UnitConversionError(
            f"pressure basis differs ('{from_unit}' vs '{to_unit}'); no atmospheric reference is "
            "configured, so the conversion is not evaluable"
        )
    if source.pint == target.pint:
        return to_store(value)
    return to_store(pint_convert(value, source.pint, target.pint, config_dir))


def unit_set_def(field: FieldDef, config_dir: Path) -> UnitSetDef | None:
    if not field.unit_set:
        return None
    return unit_table(config_dir).config.unit_sets.get(field.unit_set)
