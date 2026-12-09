import { useState } from "react";
import { GitCompareArrows } from "lucide-react";
import type { Conflict } from "@/api/types";
import { Button, Card, CardHeader, EmptyState, StatusBadge } from "@/components/ui";
import { valueWithUnit } from "@/lib/format";
import { ResolveConflictDialog } from "./ResolveConflictDialog";
import { SourceCell } from "./SourceCell";

/** Conflicting values are never auto-resolved (P4): every candidate is shown with its source. */
export function ConflictsPanel({
  equipmentId,
  conflicts,
  canEdit,
}: {
  equipmentId: string;
  conflicts: Conflict[];
  canEdit: boolean;
}) {
  const [resolving, setResolving] = useState<Conflict | null>(null);
  const open = conflicts.filter((c) => c.status === "open").length;

  return (
    <Card>
      <CardHeader
        title={`Conflicts (${open} open)`}
        description="Sources disagree on these fields. Only an engineer resolves a conflict, with a reason."
      />
      {conflicts.length === 0 ? (
        <EmptyState icon={GitCompareArrows} title="No conflicts">
          All sources agree within their stated precision.
        </EmptyState>
      ) : (
        <ul className="divide-y divide-slate-100">
          {conflicts.map((c) => (
            <li key={c.id} className="space-y-2 px-4 py-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-medium text-ink">{c.display_name}</p>
                  <p className="text-xs text-muted">{c.summary}</p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <StatusBadge kind="conflict" value={c.status} />
                  {canEdit && c.status === "open" && (
                    <Button size="sm" onClick={() => setResolving(c)}>
                      Resolve
                    </Button>
                  )}
                </div>
              </div>
              <ul className="grid grid-cols-2 gap-2">
                {c.candidates.map((cand) => {
                  const chosen = cand.id === c.chosen_extracted_field_id;
                  return (
                    <li
                      key={cand.id}
                      className={
                        chosen
                          ? "rounded border border-green-300 bg-ok-soft p-2"
                          : "rounded border border-slate-200 p-2"
                      }
                    >
                      <p className="font-mono text-xs">
                        {valueWithUnit(cand.original_value, cand.original_unit)}
                        {cand.normalised_value && (
                          <span className="text-muted">
                            {" "}
                            → {valueWithUnit(cand.normalised_value, cand.normalised_unit)}
                          </span>
                        )}
                      </p>
                      <p className="text-xxs text-muted">{cand.extraction_method_label}</p>
                      <SourceCell source={cand.source} location={cand.source_location} />
                      {chosen && <p className="mt-1 text-xs font-medium text-ok">Chosen value</p>}
                    </li>
                  );
                })}
              </ul>
              {c.status === "resolved" && (
                <p className="text-xs text-slate-600">
                  Resolved by {c.resolved_by_name ?? "–"}: “{c.resolution_reason ?? ""}”
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      <ResolveConflictDialog equipmentId={equipmentId} conflict={resolving} onClose={() => setResolving(null)} />
    </Card>
  );
}
