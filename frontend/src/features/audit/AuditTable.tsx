import { Fragment, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { AuditEntry } from "@/api/types";
import { JsonView } from "@/components/JsonView";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { formatDateTime, humanize } from "@/lib/format";

/** Audit entries with an expandable before/after JSON view per row. */
export function AuditTable({ entries }: { entries: AuditEntry[] }) {
  const [open, setOpen] = useState<Set<number>>(new Set());
  const toggle = (id: number) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <Table>
      <THead>
        <tr>
          <TH className="w-8">
            <span className="sr-only">Details</span>
          </TH>
          <TH>When</TH>
          <TH>Actor</TH>
          <TH>Action</TH>
          <TH>Entity</TH>
          <TH>Reason</TH>
        </tr>
      </THead>
      <TBody>
        {entries.map((e) => {
          const expanded = open.has(e.id);
          const Icon = expanded ? ChevronDown : ChevronRight;
          return (
            <Fragment key={e.id}>
              <TR>
                <TD>
                  <button
                    type="button"
                    aria-expanded={expanded}
                    onClick={() => toggle(e.id)}
                    className="rounded p-0.5 text-slate-500 hover:bg-slate-100"
                  >
                    <Icon aria-hidden className="size-4" />
                    <span className="sr-only">{expanded ? "Hide" : "Show"} before and after</span>
                  </button>
                </TD>
                <TD className="whitespace-nowrap text-slate-600">{formatDateTime(e.at)}</TD>
                <TD>{e.actor_name ?? "System"}</TD>
                <TD>
                  <code className="text-xs">{e.action}</code>
                </TD>
                <TD>
                  {humanize(e.entity_type)}
                  {e.entity_id && (
                    <span className="block font-mono text-xxs text-muted" title={e.entity_id}>
                      {e.entity_id.slice(0, 8)}
                    </span>
                  )}
                </TD>
                <TD className="max-w-xs text-slate-600">{e.reason ?? "–"}</TD>
              </TR>
              {expanded && (
                <tr className="bg-slate-50">
                  <td colSpan={6} className="px-4 py-3">
                    <div className="grid grid-cols-2 gap-4">
                      <JsonView label="Before" value={e.before} />
                      <JsonView label="After" value={e.after} />
                    </div>
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}
      </TBody>
    </Table>
  );
}
