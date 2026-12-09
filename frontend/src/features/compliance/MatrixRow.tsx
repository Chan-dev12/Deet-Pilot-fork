// One row of the compliance matrix: requirement, offer, classification, explanation, evidence,
// clarification and the engineer's review (confirm / override).
import { useState } from "react";
import { Check, PenLine } from "lucide-react";
import { useConfirmResult, useOverrideResult } from "@/api/hooks";
import type { ComplianceResult } from "@/api/types";
import { ProblemAlert } from "@/components/common";
import { Button, StatusBadge, TD, TR } from "@/components/ui";
import { EvidenceList } from "./EvidenceList";
import { OverrideDialog } from "./OverrideDialog";

export function MatrixRow({
  result: r,
  equipmentId,
  reviewable,
}: {
  result: ComplianceResult;
  equipmentId: string;
  /** Engineer role and the run is the offer's current run. */
  reviewable: boolean;
}) {
  const confirm = useConfirmResult(equipmentId);
  const override = useOverrideResult(equipmentId);
  const [open, setOpen] = useState(false);
  const changed = r.system_classification !== r.effective_classification;

  return (
    <TR>
      <TD className="font-medium">
        {r.title}
        <span className="block font-mono text-xxs text-muted">{r.item_key}</span>
      </TD>
      <TD className="font-mono text-xs">{r.required_display ?? "–"}</TD>
      <TD className="font-mono text-xs">{r.offered_display ?? "–"}</TD>
      <TD>
        <StatusBadge kind="classification" value={r.effective_classification} />
        {changed && (
          <span className="mt-0.5 block text-xxs text-muted">
            System result: {r.system_classification}
          </span>
        )}
        {r.deviation && (
          <span className="mt-0.5 block text-xxs text-slate-700">
            {r.deviation.number} · {r.deviation.severity ?? r.deviation.proposed_severity ?? "–"}
            {r.deviation.severity_confirmed ? " (confirmed)" : " (proposed)"}
            {r.deviation.status === "withdrawn" ? " · withdrawn" : ""}
          </span>
        )}
      </TD>
      <TD className="max-w-sm text-xs">
        <p>{r.explanation}</p>
        {(r.rule_text || r.checks.length > 0) && (
          <details className="mt-1">
            <summary className="cursor-pointer text-accent hover:underline">Rule and checks</summary>
            {r.rule_text && <p className="mt-1 text-slate-700">{r.rule_text}</p>}
            <ul className="mt-1 space-y-1">
              {r.checks.map((c) => (
                <li key={c.check_id} className="rounded bg-slate-50 px-1.5 py-1">
                  <span className="font-mono text-xxs">{c.check_id}</span>{" "}
                  <StatusBadge kind="classification" value={c.classification} />
                  <span className="block text-xxs text-slate-700">{c.explanation}</span>
                  <span className="block text-xxs text-muted">Method: {c.method}</span>
                </li>
              ))}
            </ul>
          </details>
        )}
        <span className="mt-1 block text-xxs text-muted">Method: {r.method}</span>
      </TD>
      <TD>
        <EvidenceList evidence={r.evidence} />
      </TD>
      <TD className="max-w-xs text-xs">
        {r.clarification?.needed ? (
          <>
            <p>{r.clarification.text}</p>
            <StatusBadge kind="clarification" value={r.clarification.status} className="mt-1" />
          </>
        ) : (
          <span className="text-muted">Not needed</span>
        )}
      </TD>
      <TD className="min-w-40">
        <StatusBadge kind="review" value={r.review_state} />
        {r.reviewed_by_name && <span className="mt-0.5 block text-xxs text-muted">by {r.reviewed_by_name}</span>}
        {r.override_reason && (
          <p className="mt-1 text-xxs text-slate-700">
            <span className="font-semibold">Reason:</span> {r.override_reason}
          </p>
        )}
        {reviewable && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {r.review_state === "unreviewed" && (
              <Button size="sm" variant="secondary" loading={confirm.isPending} onClick={() => confirm.mutate(r.id)}>
                <Check aria-hidden className="size-3.5" />
                Confirm
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>
              <PenLine aria-hidden className="size-3.5" />
              Override
            </Button>
          </div>
        )}
        {confirm.error && <ProblemAlert error={confirm.error} title="Not confirmed" />}
        <OverrideDialog
          result={r}
          open={open}
          onClose={() => setOpen(false)}
          onSubmit={(classification, reason) => override.mutateAsync({ resId: r.id, classification, reason })}
        />
      </TD>
    </TR>
  );
}
