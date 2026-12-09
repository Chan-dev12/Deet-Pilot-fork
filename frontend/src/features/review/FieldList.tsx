// Right half of the review split view: MDS fields grouped by MDS group (collapsible sections).
import { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { Revision } from "@/api/types";
import { Card, CardHeader } from "@/components/ui";
import { FieldRow } from "./FieldRow";
import { needsAttention } from "./lib";

export function FieldList({
  revision,
  equipmentId,
  editable,
  selectedKey,
  onSelect,
}: {
  revision: Revision;
  equipmentId: string;
  editable: boolean;
  selectedKey: string | null;
  onSelect: (fieldKey: string) => void;
}) {
  const [onlyAttention, setOnlyAttention] = useState(false);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  const toggle = (key: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  const groups = revision.groups
    .map((g) => ({ ...g, fields: onlyAttention ? g.fields.filter(needsAttention) : g.fields }))
    .filter((g) => g.fields.length > 0 || !onlyAttention);
  const shown = groups.reduce((n, g) => n + g.fields.length, 0);

  return (
    <Card>
      <CardHeader
        title="MDS fields"
        description="Select a field to show its source. Every value keeps its original text, unit and source."
        actions={
          <label className="flex items-center gap-1.5 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={onlyAttention}
              onChange={(e) => setOnlyAttention(e.target.checked)}
            />
            Only items needing attention
          </label>
        }
      />
      {onlyAttention && shown === 0 && (
        <p className="p-4 text-sm text-muted">No field needs attention in this revision.</p>
      )}
      {groups.map((g) => {
        const open = !collapsed.has(g.key);
        const pending = g.fields.filter(needsAttention).length;
        const panelId = `group-${g.key}`;
        return (
          <section key={g.key} className="border-b border-line last:border-b-0">
            <h3>
              <button
                type="button"
                aria-expanded={open}
                aria-controls={panelId}
                onClick={() => toggle(g.key)}
                className="flex w-full items-center gap-2 bg-slate-50 px-3 py-2 text-left text-xs font-semibold tracking-wide text-slate-700 uppercase hover:bg-slate-100"
              >
                {open ? (
                  <ChevronDown aria-hidden className="size-3.5" />
                ) : (
                  <ChevronRight aria-hidden className="size-3.5" />
                )}
                {g.name}
                <span className="ml-auto font-normal normal-case text-muted">
                  {g.fields.length} field{g.fields.length === 1 ? "" : "s"}
                  {pending > 0 ? ` · ${pending} need attention` : ""}
                </span>
              </button>
            </h3>
            {open && (
              <ul id={panelId} className="divide-y divide-slate-100">
                {g.fields.map((f) => (
                  <FieldRow
                    key={f.id}
                    field={f}
                    revisionId={revision.id}
                    equipmentId={equipmentId}
                    editable={editable}
                    selected={f.field_key === selectedKey}
                    onSelect={() => onSelect(f.field_key)}
                  />
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </Card>
  );
}
