"""Deterministic code / material checks: ``designation_match`` and ``material_match``."""

from __future__ import annotations

import re

from app.engines.compliance.config import CheckDef, MaterialsConfig
from app.engines.compliance.context import (
    CheckContext,
    MethodResult,
    Source,
    missing,
    requirement_missing,
    several_values,
    sources_for,
)
from app.engines.compliance.lexicon import clean, contains, phrase_regex
from app.engines.schema import DesignationDef
from app.engines.types import FieldValue


def _requirement_texts(req: FieldValue) -> list[str]:
    return [t for t in (req.text_value, req.original_value, req.display_value) if t]


def parse_codes(text: str, designation: DesignationDef, continuation: str | None) -> list[str]:
    """Codes in the text by the schema designation pattern; a configured continuation pattern
    collects further codes of a combined designation ("Plan 11/53B" -> ["11", "53B"])."""
    codes: list[str] = []
    follow = re.compile(continuation) if continuation else None
    for match in re.finditer(designation.pattern, text):
        found = [match.group(1)]
        pos = match.end()
        while follow is not None:
            more = follow.match(text[pos:])
            if more is None:
                break
            found.append(more.group(1))
            pos += more.end()
        for code in found:
            code = code.upper() if designation.upper else code
            if code not in codes:
                codes.append(code)
    return codes


def _unrecognised(
    sources: list[Source],
    required: str,
    rule: str,
    reason: str,
    explanation: str,
    details: dict[str, str] | None = None,
) -> MethodResult:
    return MethodResult(
        classification="unclear",
        reason=reason,
        required_display=required,
        offered_display=sources[0].offered_text,
        explanation=explanation,
        rule_text=rule,
        evidence=[s.evidence for s in sources],
        texts=[s.quote for s in sources],
        details=dict(details or {}),
    )


def designation_match(check: CheckDef, ctx: CheckContext) -> MethodResult:
    field = ctx.field(check.field_key)
    if field.designation is None:
        raise ValueError(f"{check.id}: field {field.key} has no designation pattern")
    designation = field.designation
    continuation = check.params.get("continuation_pattern")
    rule = "Rule: exact code match"
    req = ctx.requirement(check.field_key)
    required_codes: list[str] = []
    for text in _requirement_texts(req) if req else []:
        required_codes = parse_codes(text, designation, continuation)
        if required_codes:
            break
    if not required_codes:
        return requirement_missing(field, rule)
    required = ctx.required_display(check.field_key)
    sources = sources_for(check, ctx)
    if not sources:
        return missing(required, rule)
    coded: list[tuple[Source, list[str]]] = []
    for source in sources:
        for text in source.value_texts:
            codes = parse_codes(text, designation, continuation)
            if codes:
                coded.append((source, codes))
                break
    if len({frozenset(codes) for _, codes in coded}) > 1:
        return several_values(
            ctx,
            field,
            required,
            rule,
            [designation.format.format("/".join(codes)) for _, codes in coded],
            [s.evidence for s, _ in coded],
            [s.quote for s, _ in coded],
        )
    for source, offered_codes in coded:
        offered = designation.format.format("/".join(offered_codes))
        same = set(offered_codes) == set(required_codes)
        explanation = (
            f"Offered {offered} matches required {required}"
            if same
            else f"Offered {offered} differs from required {required}"
        )
        note = check.params.get("combined_note")
        if not same and note and (len(offered_codes) > 1 or len(required_codes) > 1):
            explanation += f"; {note}"
        return MethodResult(
            classification="compliant" if same else "deviating",
            reason="code_match" if same else "code_mismatch",
            required_display=required,
            offered_display=offered,
            explanation=explanation,
            rule_text=rule,
            evidence=[source.evidence],
            texts=[source.quote],
            value_found=True,
            details={
                "required_code": "/".join(required_codes),
                "offered_code": "/".join(offered_codes),
            },
        )
    return _unrecognised(
        sources,
        required,
        rule,
        "no_code",
        f"No {field.name} code recognised in the offer",
        {"required_code": "/".join(required_codes)},
    )


def resolve_grades(text: str, materials: MaterialsConfig) -> tuple[list[str], list[str]]:
    """(canonical grades found, vague material terms found) in the text."""
    grades: list[str] = []
    for grade in materials.grades:
        if any(contains(text, alias, alnum_boundary=True) for alias in grade.aliases):
            grades.append(grade.canonical)
    vague = [term for term in materials.vague_terms if contains(text, term)]
    return grades, vague


def unlisted_grades(text: str, materials: MaterialsConfig) -> list[str]:
    """Grade-like text that is not a listed alias (review R1): every alias occurrence is masked,
    then the configured ``unlisted_grade_patterns`` are searched in what is left."""
    masked = list(clean(text))
    for grade in materials.grades:
        for alias in grade.aliases:
            for match in phrase_regex(alias, alnum_boundary=True).finditer("".join(masked)):
                masked[match.start() : match.end()] = "#" * (match.end() - match.start())
    found: list[str] = []
    for pattern in materials.unlisted_grade_patterns:
        for match in re.finditer(pattern, "".join(masked)):
            token = " ".join(match.group(0).split())
            if token not in found:
                found.append(token)
            # Mask it so a later (shorter) pattern does not report the same grade again.
            masked[match.start() : match.end()] = "#" * (match.end() - match.start())
    return found


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def material_match(check: CheckDef, ctx: CheckContext) -> MethodResult:
    field = ctx.field(check.field_key)
    materials = ctx.config.materials
    rule = "Rule: same material grade"
    req = ctx.requirement(check.field_key)
    req_texts = _requirement_texts(req) if req else []
    if not req_texts:
        return requirement_missing(field, rule)
    required_grades: list[str] = []
    for text in req_texts:
        required_grades, _ = resolve_grades(text, materials)
        if required_grades:
            break
    required = ctx.required_display(check.field_key)
    sources = sources_for(check, ctx)
    if not sources:
        return missing(required, rule)
    graded: list[tuple[Source, list[str]]] = []
    for source in sources:
        for text in source.value_texts:
            grades, _ = resolve_grades(text, materials)
            if grades:
                graded.append((source, grades))
                break
    if len({frozenset(grades) for _, grades in graded}) > 1:
        return several_values(
            ctx,
            field,
            required,
            rule,
            [s.offered_text for s, _ in graded],
            [s.evidence for s, _ in graded],
            [s.quote for s, _ in graded],
        )
    vague_seen: list[str] = []
    for source in sources:
        for text in source.value_texts:
            if not required_grades and _norm(text) == _norm(req_texts[0]):
                return MethodResult(
                    classification="compliant",
                    reason="material_match",
                    required_display=required,
                    offered_display=source.offered_text,
                    explanation=f"Offered {source.offered_text} matches required {required} "
                    "(identical text)",
                    rule_text=rule,
                    evidence=[source.evidence],
                    texts=[source.quote],
                    value_found=True,
                )
            grades, vague = resolve_grades(text, materials)
            if not grades:
                vague_seen.extend(v for v in vague if v not in vague_seen)
                continue
            result = MethodResult(
                classification="unclear",
                reason="several_grades",
                required_display=required,
                offered_display=source.offered_text,
                explanation=f"The offer names several grades ({', '.join(grades)})",
                rule_text=rule,
                evidence=[source.evidence],
                texts=[source.quote],
                value_found=True,
                details={"offered_grade": "; ".join(grades)},
            )
            if len(grades) > 1:
                return result
            unlisted = unlisted_grades(text, materials)
            if unlisted:
                result.reason = "unlisted_grade"
                result.explanation = (
                    f"The offer also names {', '.join(unlisted)}, which is not in the configured "
                    "grade list; manual comparison required"
                )
                result.details["unlisted_grade"] = "; ".join(unlisted)
                return result
            if len(required_grades) == 1:
                same = grades[0] == required_grades[0]
                result.details["required_grade"] = required_grades[0]
            else:
                result.reason = "requirement_grade_unknown"
                result.explanation = (
                    f"The required material {required} is not in the configured grade list; "
                    "manual comparison required"
                )
                return result
            result.classification = "compliant" if same else "deviating"
            result.reason = "material_match" if same else "material_mismatch"
            result.explanation = (
                f"Offered {source.offered_text} matches required {required}"
                if same
                else f"Offered {source.offered_text} differs from required {required}"
            )
            return result
    if vague_seen:
        return _unrecognised(
            sources,
            required,
            rule,
            "no_grade",
            f"Generic material stated without a grade ({', '.join(vague_seen)})",
        )
    return _unrecognised(
        sources, required, rule, "not_recognised", "No material grade recognised in the offer"
    )
