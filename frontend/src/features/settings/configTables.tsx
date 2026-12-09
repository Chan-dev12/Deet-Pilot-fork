// Generic renderers for GET /system/config. The contract lists the sections but not every attribute,
// so each table reads well-known keys and falls back to "–" rather than guessing values.
import { CheckCircle2, MinusCircle } from "lucide-react";
import { Badge, EmptyState, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { humanize } from "@/lib/format";

type Row = Record<string, unknown>;

export function pick(row: Row, ...keys: string[]): string | null {
  for (const key of keys) {
    const v = row[key];
    if (v === null || v === undefined || v === "") continue;
    if (typeof v === "string" || typeof v === "number") return String(v);
    if (typeof v === "boolean") return v ? "Yes" : "No";
    if (Array.isArray(v)) return v.map(String).join(", ");
  }
  return null;
}

function YesNo({ value }: { value: unknown }) {
  if (value === true)
    return (
      <span className="inline-flex items-center gap-1 text-xs text-ok">
        <CheckCircle2 aria-hidden className="size-3.5" /> Yes
      </span>
    );
  return (
    <span className="inline-flex items-center gap-1 text-xs text-slate-500">
      <MinusCircle aria-hidden className="size-3.5" /> No
    </span>
  );
}

export function FieldSchemaTable({ fields, groupNames }: { fields: Row[]; groupNames: Record<string, string> }) {
  if (fields.length === 0) return <EmptyState title="No fields in the schema response" />;
  return (
    <Table>
      <THead>
        <tr>
          <TH>Field</TH>
          <TH>Group</TH>
          <TH>Value type</TH>
          <TH>Unit set</TH>
          <TH>Pressure basis</TH>
          <TH className="text-right">Display precision</TH>
          <TH>Party</TH>
          <TH>Required (DA-007)</TH>
        </tr>
      </THead>
      <TBody>
        {fields.map((f, i) => {
          const group = pick(f, "group", "group_key");
          return (
            <TR key={pick(f, "key", "field_key") ?? i}>
              <TD>
                <span className="font-medium">{pick(f, "name", "display_name") ?? "–"}</span>
                <span className="block font-mono text-xxs text-muted">{pick(f, "key", "field_key")}</span>
              </TD>
              <TD className="text-xs">{group ? (groupNames[group] ?? humanize(group)) : "–"}</TD>
              <TD className="text-xs">{pick(f, "value_type") ?? "–"}</TD>
              <TD className="text-xs">{pick(f, "unit_set", "canonical_unit") ?? "–"}</TD>
              <TD className="text-xs">{pick(f, "pressure_basis") ?? "–"}</TD>
              <TD className="text-right text-xs tabular-nums">{pick(f, "precision") ?? "–"}</TD>
              <TD className="text-xs">{pick(f, "party") ?? "–"}</TD>
              <TD>
                <YesNo value={f.required} />
              </TD>
            </TR>
          );
        })}
      </TBody>
    </Table>
  );
}

export function RulesTable({ rules }: { rules: Row[] }) {
  if (rules.length === 0) return <EmptyState title="No rules configured" />;
  return (
    <Table>
      <THead>
        <tr>
          <TH>Rule</TH>
          <TH>Description</TH>
          <TH>Check</TH>
          <TH>Severity</TH>
          <TH>Enabled</TH>
          <TH>Approval status</TH>
          <TH>Reference</TH>
        </tr>
      </THead>
      <TBody>
        {rules.map((r, i) => (
          <TR key={pick(r, "id", "rule_id") ?? i}>
            <TD className="font-mono text-xs whitespace-nowrap">{pick(r, "id", "rule_id") ?? "–"}</TD>
            <TD className="max-w-md text-xs">
              {pick(r, "name", "title") && <span className="block font-medium">{pick(r, "name", "title")}</span>}
              {pick(r, "description", "message") ?? ""}
            </TD>
            <TD className="text-xs">{pick(r, "check_type", "check", "type") ?? "–"}</TD>
            <TD className="text-xs">{pick(r, "severity") ?? "–"}</TD>
            <TD>{"enabled" in r ? <YesNo value={r.enabled} /> : <span className="text-xs text-muted">–</span>}</TD>
            <TD>
              <StatusBadge kind="approval" value={pick(r, "approval_status")} label={pick(r, "approval_status") ? undefined : "Not stated"} />
            </TD>
            <TD className="text-xs">{pick(r, "reference", "references", "assumption") ?? "–"}</TD>
          </TR>
        ))}
      </TBody>
    </Table>
  );
}

/** Active = enabled and not `proposed` (config/compliance/items.yaml); an explicit `active` wins. */
function isActive(item: Row): boolean {
  if (typeof item.active === "boolean") return item.active;
  return item.enabled !== false && item.approval_status !== "proposed";
}

function CheckList({ checks }: { checks: unknown }) {
  if (!Array.isArray(checks) || checks.length === 0) return <span className="text-muted">–</span>;
  return (
    <ul className="space-y-0.5">
      {(checks as Row[]).map((c, i) => (
        <li key={pick(c, "id") ?? i}>
          <span className="font-mono">{pick(c, "id") ?? "–"}</span>
          <span className="text-muted">
            {" "}
            · {pick(c, "field_key") ?? "–"} · {pick(c, "method") ?? "–"}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function ComplianceItemsTable({ items }: { items: Row[] }) {
  if (items.length === 0) return <EmptyState title="No compliance items configured" />;
  return (
    <Table>
      <THead>
        <tr>
          <TH>Item</TH>
          <TH>Title</TH>
          <TH>Checks</TH>
          <TH>Proposed severity</TH>
          <TH>Active</TH>
          <TH>Approval status</TH>
          <TH>Reference</TH>
        </tr>
      </THead>
      <TBody>
        {items.map((it, i) => (
          <TR key={pick(it, "key", "id", "item_key") ?? i}>
            <TD className="font-mono text-xs whitespace-nowrap">{pick(it, "key", "id", "item_key") ?? "–"}</TD>
            <TD className="text-xs">{pick(it, "title", "name") ?? "–"}</TD>
            <TD className="max-w-xs text-xs">
              <CheckList checks={it.checks} />
            </TD>
            <TD className="text-xs">{pick(it, "proposed_severity") ?? "–"}</TD>
            <TD>
              <YesNo value={isActive(it)} />
            </TD>
            <TD>
              <StatusBadge kind="approval" value={pick(it, "approval_status")} label={pick(it, "approval_status") ? undefined : "Not stated"} />
            </TD>
            <TD className="text-xs">{pick(it, "references", "reference", "assumption") ?? "–"}</TD>
          </TR>
        ))}
      </TBody>
    </Table>
  );
}

export function AssumptionsTable({ items }: { items: { code: string; text: string; where?: string | null }[] }) {
  if (items.length === 0) return <EmptyState title="No demo assumptions listed" />;
  return (
    <Table>
      <THead>
        <tr>
          <TH>Code</TH>
          <TH>Assumption</TH>
          <TH>Where</TH>
        </tr>
      </THead>
      <TBody>
        {items.map((a) => (
          <TR key={a.code}>
            <TD>
              <Badge tone="warn">{a.code}</Badge>
            </TD>
            <TD className="max-w-2xl text-xs">{a.text}</TD>
            <TD className="font-mono text-xxs text-slate-600">{a.where ?? "–"}</TD>
          </TR>
        ))}
      </TBody>
    </Table>
  );
}
