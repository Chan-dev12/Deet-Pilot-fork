// A deterministic derivation proposal (e.g. DRV-FLOW-001 unit conversion + rounding). The value
// was computed in Python (P2); the engineer accepts or rejects it, nothing is applied automatically.
import { Calculator } from "lucide-react";
import type { Derivation } from "@/api/types";
import { Button, StatusBadge } from "@/components/ui";

export function DerivationCard({
  derivation,
  canDecide,
  busy,
  onDecide,
}: {
  derivation: Derivation;
  canDecide: boolean;
  busy: boolean;
  onDecide: (accept: boolean) => void;
}) {
  const pending = derivation.decision === "pending";
  return (
    <div className="mt-2 rounded-md border border-blue-200 bg-blue-50/60 p-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 font-semibold text-slate-800">
          <Calculator aria-hidden className="size-3.5" />
          Derivation proposal {derivation.rule_id}
        </p>
        <StatusBadge kind="decision" value={derivation.decision} />
      </div>
      <p className="mt-1 text-slate-700">{derivation.explanation}</p>
      <p className="mt-1">
        <span className="text-muted">Proposed value: </span>
        <span className="font-mono text-sm font-semibold text-ink">{derivation.proposed_display}</span>
        {derivation.assumption && <span className="ml-2 text-muted">(assumption {derivation.assumption})</span>}
      </p>
      {!pending && derivation.decided_by_name && (
        <p className="mt-1 text-muted">Decided by {derivation.decided_by_name}</p>
      )}
      {pending && canDecide && (
        <div className="mt-2 flex gap-2">
          <Button size="sm" loading={busy} onClick={() => onDecide(true)}>
            Accept {derivation.proposed_display}
          </Button>
          <Button size="sm" variant="secondary" disabled={busy} onClick={() => onDecide(false)}>
            Reject
          </Button>
        </div>
      )}
    </div>
  );
}
