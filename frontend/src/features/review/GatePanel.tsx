// Approval gate (blockers from GET /mds-revisions/{rid}/gate) and the revision workflow actions:
// submit (engineer), approve / return to draft (approver, never the submitter; P6).
import { useState } from "react";
import { CheckCircle2, Send, ShieldCheck, Undo2 } from "lucide-react";
import { useGate, useRevisionAction } from "@/api/hooks";
import type { Revision } from "@/api/types";
import { useCurrentUser, usePermissions } from "@/app/auth";
import { DisabledReason, ProblemAlert } from "@/components/common";
import { QueryState } from "@/components/QueryState";
import { Alert, Button, Card, CardBody, CardHeader, ConfirmDialog } from "@/components/ui";
import { formatDateTime } from "@/lib/format";

type Pending = "submit" | "approve" | "return" | null;

export function GatePanel({
  revision,
  equipmentId,
  onSelectField,
}: {
  revision: Revision;
  equipmentId: string;
  onSelectField: (fieldKey: string) => void;
}) {
  const gate = useGate(revision.id);
  const user = useCurrentUser();
  const { canEdit, canApprove } = usePermissions();
  const action = useRevisionAction(equipmentId);
  const [dialog, setDialog] = useState<Pending>(null);
  const isSubmitter = !!revision.submitted_by_name && revision.submitted_by_name === user.username;

  return (
    <Card>
      <CardHeader title="Approval gate" description="Every blocker must be cleared before the revision can be submitted or approved." />
      <CardBody className="space-y-3">
        <QueryState query={gate} loadingLabel="Checking gate…">
          {(g) =>
            g.ready ? (
              <Alert tone="ok" title="Ready for approval">
                No blockers: every required value is present, conflicts are resolved and flagged values are reviewed.
              </Alert>
            ) : (
              <Alert tone="warn" title={`${g.blockers.length} blocker${g.blockers.length === 1 ? "" : "s"}`}>
                <ul className="mt-1 space-y-0.5">
                  {g.blockers.map((b, i) => (
                    <li key={`${b.code}-${b.field_key ?? i}`} className="text-xs">
                      {b.field_key ? (
                        <button
                          type="button"
                          className="text-left underline decoration-dotted hover:text-accent"
                          onClick={() => onSelectField(b.field_key!)}
                        >
                          {b.message}
                        </button>
                      ) : (
                        b.message
                      )}
                      <span className="ml-1 font-mono text-xxs text-muted">{b.code}</span>
                    </li>
                  ))}
                </ul>
              </Alert>
            )
          }
        </QueryState>

        {revision.state === "draft" && (
          <div className="space-y-1">
            <Button disabled={!canEdit || !gate.data?.ready} onClick={() => setDialog("submit")}>
              <Send aria-hidden className="size-4" />
              Submit for approval
            </Button>
            {!canEdit && <DisabledReason>Engineer role required.</DisabledReason>}
            {canEdit && gate.data && !gate.data.ready && (
              <DisabledReason>Clear the blockers above before submitting.</DisabledReason>
            )}
          </div>
        )}

        {revision.state === "in_review" && (
          <div className="space-y-1">
            <p className="text-xs text-slate-700">
              Submitted by {revision.submitted_by_name ?? "–"} on {formatDateTime(revision.submitted_at)}.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button disabled={!canApprove || isSubmitter} onClick={() => setDialog("approve")}>
                <ShieldCheck aria-hidden className="size-4" />
                Approve revision
              </Button>
              <Button variant="secondary" disabled={!canApprove} onClick={() => setDialog("return")}>
                <Undo2 aria-hidden className="size-4" />
                Return to draft
              </Button>
            </div>
            {!canApprove && <DisabledReason>Approver role required to approve or return.</DisabledReason>}
            {canApprove && isSubmitter && (
              <DisabledReason>
                You submitted this revision. Another approver must approve it (separation of duties).
              </DisabledReason>
            )}
          </div>
        )}

        {revision.state === "approved" && (
          <Alert tone="ok" title="Engineer approved">
            <span className="inline-flex items-center gap-1">
              <CheckCircle2 aria-hidden className="size-3.5" />
              Approved by {revision.approved_by_name ?? "–"} on {formatDateTime(revision.approved_at)}. Approved
              revisions are immutable; changes go into a new draft (MDS Generation).
            </span>
          </Alert>
        )}

        {action.error && !dialog && <ProblemAlert error={action.error} />}
      </CardBody>

      <ConfirmDialog
        open={dialog === "submit"}
        onClose={() => setDialog(null)}
        title={`Submit ${revision.label} for approval`}
        description="The revision is locked for editing while it is in review. An approver who is not you must approve it."
        confirmLabel="Submit for approval"
        onConfirm={() => action.mutateAsync({ rid: revision.id, action: "submit", body: {} })}
      />
      <ConfirmDialog
        open={dialog === "approve"}
        onClose={() => setDialog(null)}
        title={`Approve ${revision.label}`}
        description="Approval is your explicit decision. The approved revision becomes immutable and is the baseline for vendor compliance."
        confirmLabel="Approve"
        onConfirm={() =>
          action.mutateAsync({
            rid: revision.id,
            action: "approve",
            body: { content_sha256: revision.content_sha256 },
          })
        }
      >
        <p className="text-xs text-slate-700">
          You are approving the content you loaded (fingerprint{" "}
          <span className="font-mono">{revision.content_sha256.slice(0, 12)}…</span>). If it changed since, the
          approval is refused and you must reload.
        </p>
      </ConfirmDialog>
      <ConfirmDialog
        open={dialog === "return"}
        onClose={() => setDialog(null)}
        title={`Return ${revision.label} to draft`}
        description="The engineer can edit the revision again and must resubmit it."
        confirmLabel="Return to draft"
        reasonMinLength={5}
        onConfirm={(reason) => action.mutateAsync({ rid: revision.id, action: "return", body: { reason } })}
      />
    </Card>
  );
}
