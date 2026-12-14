import { AlertTriangle, GitCompareArrows } from "lucide-react";
import type { ExtractedField } from "@/api/types";
import { Badge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { humanize, valueWithUnit } from "@/lib/format";
import { SourceCell } from "./SourceCell";

const LOW_CONFIDENCE = "low_confidence";
/** Normalisation outcomes that need no warning (others: ambiguous, unknown_unit, incompatible, not_numeric). */
const NORMAL_STATUSES = new Set(["ok", "not_applicable"]);

function Original({ f }: { f: ExtractedField }) {
  return <span className="font-mono text-xs">{valueWithUnit(f.original_value, f.original_unit)}</span>;
}

function Normalised({ f }: { f: ExtractedField }) {
  const value = f.normalised_value ?? f.text_value;
  return (
    <div className="text-xs">
      <span className="font-mono">{valueWithUnit(value, f.normalised_value ? f.normalised_unit : null)}</span>
      {f.pressure_basis && <span className="ml-1 text-muted">({f.pressure_basis})</span>}
      {f.normalisation_status && !NORMAL_STATUSES.has(f.normalisation_status) && (
        <span className="mt-0.5 block text-warn">
          {humanize(f.normalisation_status)}
          {f.normalisation_note ? `: ${f.normalisation_note}` : ""}
        </span>
      )}
    </div>
  );
}

function Confidence({ f }: { f: ExtractedField }) {
  const low = f.flags.includes(LOW_CONFIDENCE);
  return (
    <span className={low ? "flex items-center gap-1 text-warn" : "text-slate-700"}>
      {low && <AlertTriangle aria-hidden className="size-3.5" />}
      <span className="font-mono text-xs">{f.confidence ?? "–"}</span>
      {low && <span className="text-xs">Low</span>}
    </span>
  );
}

/** One group of extracted fields; values are shown exactly as the API sends them (strings). */
/** `resolvedConflictKeys`: fields whose conflict an engineer has resolved. The sources still disagree (P4), so
 * the row keeps a badge, but it no longer reads as an open problem. */
export function FieldTable({
  fields,
  resolvedConflictKeys = new Set(),
}: {
  fields: ExtractedField[];
  resolvedConflictKeys?: ReadonlySet<string>;
}) {
  return (
    <Table>
      <THead>
        <tr>
          <TH>Field</TH>
          <TH>Original</TH>
          <TH>Normalised</TH>
          <TH>Method</TH>
          <TH>Confidence</TH>
          <TH>Source</TH>
          <TH>Flags</TH>
        </tr>
      </THead>
      <TBody>
        {fields.map((f) => (
          <TR key={f.id}>
            <TD>
              <span className="font-medium">{f.display_name}</span>
              <span className="block font-mono text-xxs text-muted">{f.field_key}</span>
            </TD>
            <TD>
              <Original f={f} />
            </TD>
            <TD>
              <Normalised f={f} />
            </TD>
            <TD className="text-xs">{f.extraction_method_label}</TD>
            <TD>
              <Confidence f={f} />
            </TD>
            <TD>
              <SourceCell source={f.source} location={f.source_location} />
            </TD>
            <TD>
              <div className="flex flex-wrap gap-1">
                {f.conflict &&
                  (resolvedConflictKeys.has(f.field_key) ? (
                    <Badge tone="neutral">
                      <GitCompareArrows aria-hidden className="size-3.5" />
                      Conflict resolved
                    </Badge>
                  ) : (
                    <Badge tone="warn">
                      <GitCompareArrows aria-hidden className="size-3.5" />
                      Conflict
                    </Badge>
                  ))}
                {f.flags.map((flag) => (
                  <Badge key={flag} tone={flag === LOW_CONFIDENCE ? "warn" : "neutral"}>
                    {flag === LOW_CONFIDENCE && <AlertTriangle aria-hidden className="size-3.5" />}
                    {humanize(flag)}
                  </Badge>
                ))}
                {!f.conflict && f.flags.length === 0 && <span className="text-xs text-muted">–</span>}
              </div>
            </TD>
          </TR>
        ))}
      </TBody>
    </Table>
  );
}
