// Small helpers for the Engineer Review screen (display only; no arithmetic on engineering values).
import type { MdsField, Revision, SourceRef } from "@/api/types";

/** 0-based column index -> spreadsheet column letters (0 -> A, 25 -> Z, 26 -> AA). */
export function columnLetter(index: number): string {
  let n = index + 1;
  let out = "";
  while (n > 0) {
    const rem = (n - 1) % 26;
    out = String.fromCharCode(65 + rem) + out;
    n = Math.floor((n - 1) / 26);
  }
  return out;
}

/** A field needs the engineer's attention until it is reviewed or its blocker is cleared. */
export function needsAttention(f: MdsField): boolean {
  if (f.status === "missing" || f.status === "conflict") return true;
  if (f.derivation?.decision === "pending") return true;
  return f.attention_reasons.length > 0 && !f.reviewed;
}

/** "Sheet1!C14" / "p.2 table 1 r3 c2" style label, preferring the backend's own label. */
export function sourceLabel(source: SourceRef | null): string {
  if (!source) return "No source";
  if (source.label) return source.label;
  if (source.kind === "excel_cell") return `${source.sheet ?? "Sheet"}!${source.cell ?? "?"}`;
  return `p.${source.page ?? "?"}`;
}

/** Every field of the revision, in group order. */
export function allFields(rev: Revision): MdsField[] {
  return rev.groups.flatMap((g) => g.fields);
}

/** Distinct source documents referenced by the revision's fields (document switcher). */
export function sourceDocuments(rev: Revision): { id: string; name: string }[] {
  const seen = new Map<string, string>();
  for (const f of allFields(rev)) {
    if (f.source && !seen.has(f.source.document_id)) {
      seen.set(f.source.document_id, f.source.document_name ?? "Document");
    }
  }
  return Array.from(seen, ([id, name]) => ({ id, name }));
}

/** True when the revision is editable by the current user (draft + engineer role). */
export function canEditRevision(rev: Revision, canEdit: boolean): boolean {
  return canEdit && rev.state === "draft";
}
