// TBE workflow: submit (engineer) and approve (approver, not the submitter, never while
// provisional; P6/P13). Recalculation lives with the evaluation header.
import { useState } from "react";
import { Send, ShieldCheck } from "lucide-react";
import { useTbeAction } from "@/api/hooks";
import type { Tbe } from "@/api/types";
import { useCurrentUser, usePermissions } from "@/app/auth";
import { DisabledReason, ProblemAlert } from "@/components/common";
import { Alert, Button, ConfirmDialog } from "@/components/ui";
import { formatDateTime } from "@/lib/format";

export function TbeWorkflow({ tbe, equipmentId }: { tbe: Tbe; equipmentId: string }) {
  const user = useCurrentUser();
  const { canEdit, canApprove } = usePermissions();
  const action = useTbeAction(equipmentId);
  const [dialog, setDialog] = useState<"submit" | "approve" | null>(null);
  const isSubmitter = !!tbe.submitted_by_name && tbe.submitted_by_name === user.username;

  if (tbe.state === "approved") {
    return (
      <Alert tone="ok" title="Technical evaluation approved">
        Approved by {tbe.approved_by_name ?? "–"} on {formatDateTime(tbe.approved_at)}. Creating a new evaluation
        starts a new draft; this one stays as approved.
      </Alert>
    );
  }

  return (
    <div className="space-y-2">
      {tbe.state === "draft" && (
        <div className="space-y-1">
          <Button disabled={!canEdit || tbe.provisional} onClick={() => setDialog("submit")}>
            <Send aria-hidden className="size-4" />
            Submit for approval
          </Button>
          {!canEdit && <DisabledReason>Engineer role required.</DisabledReason>}
          {canEdit && tbe.provisional && (
            <DisabledReason>
              Submit is available once the evaluation is no longer provisional: confirm every compliance result
              and deviation severity, then recalculate. A submitted evaluation cannot be recalculated, and a
              provisional one cannot be approved.
            </DisabledReason>
          )}
        </div>
      )}
      {tbe.state === "submitted" && (
        <div className="space-y-1">
          <p className="text-xs text-slate-700">
            Submitted by {tbe.submitted_by_name ?? "–"}
            {tbe.submitted_at ? ` on ${formatDateTime(tbe.submitted_at)}` : ""}.
          </p>
          <Button disabled={!canApprove || isSubmitter || tbe.provisional} onClick={() => setDialog("approve")}>
            <ShieldCheck aria-hidden className="size-4" />
            Approve evaluation
          </Button>
          {!canApprove && <DisabledReason>Approver role required.</DisabledReason>}
          {canApprove && isSubmitter && (
            <DisabledReason>You submitted this evaluation. Another approver must approve it.</DisabledReason>
          )}
          {canApprove && tbe.provisional && (
            <DisabledReason>
              Provisional evaluations cannot be approved (see the reasons above). A submitted evaluation cannot be
              recalculated or returned to draft in this version.
            </DisabledReason>
          )}
        </div>
      )}
      {action.error && !dialog && <ProblemAlert error={action.error} />}

      <ConfirmDialog
        open={dialog === "submit"}
        onClose={() => setDialog(null)}
        title="Submit the technical evaluation"
        description="Scores are recomputed on submit. A submitted evaluation can no longer be recalculated."
        confirmLabel="Submit"
        onConfirm={() => action.mutateAsync({ tid: tbe.id, action: "submit" })}
      />
      <ConfirmDialog
        open={dialog === "approve"}
        onClose={() => setDialog(null)}
        title="Approve the technical evaluation"
        description="Technical evaluation only — not a commercial selection. Approval is your explicit decision and is audited."
        confirmLabel="Approve"
        onConfirm={() => action.mutateAsync({ tid: tbe.id, action: "approve" })}
      />
    </div>
  );
}
