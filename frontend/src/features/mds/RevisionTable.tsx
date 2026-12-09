import { useState } from "react";
import { ClipboardCheck, CopyPlus, Send, Trash2 } from "lucide-react";
import { Link, useNavigate } from "react-router";
import { useRevision, useRevisionAction } from "@/api/hooks";
import type { MdsOverview, RevisionSummary } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { useSelection } from "@/app/context";
import { DisabledReason, ExportButton, ProblemAlert } from "@/components/common";
import { Badge, Button, ConfirmDialog, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { formatDateTime } from "@/lib/format";

/** Issue-for-enquiry state needs the full revision (issued_at is not in the summary). */
function IssueControl({ equipmentId, revision }: { equipmentId: string; revision: RevisionSummary }) {
  const { canEdit } = usePermissions();
  const detail = useRevision(revision.id);
  const action = useRevisionAction(equipmentId);
  const [open, setOpen] = useState(false);
  if (detail.isPending) return null;
  const issuedAt = detail.data?.issued_at ?? null;
  if (issuedAt) {
    return (
      <Badge tone="ok">
        <Send aria-hidden className="size-3.5" />
        Issued for enquiry {formatDateTime(issuedAt)}
      </Badge>
    );
  }
  return (
    <>
      <Button size="sm" variant="secondary" disabled={!canEdit} onClick={() => setOpen(true)}>
        <Send aria-hidden className="size-3.5" />
        Issue for enquiry
      </Button>
      <ConfirmDialog
        open={open}
        onClose={() => setOpen(false)}
        title={`Issue ${revision.label} for enquiry`}
        description="Issuing records that this approved revision is the baseline sent to vendors."
        confirmLabel="Issue for enquiry"
        onConfirm={() => action.mutateAsync({ rid: revision.id, action: "issue" })}
      >
        <p className="text-sm text-slate-700">
          Only an approved revision that has been issued for enquiry exports without the watermark
          “DRAFT – NOT FOR VENDOR RELEASE”. Exports of drafts, revisions in review and unissued
          approved revisions keep the watermark.
        </p>
      </ConfirmDialog>
    </>
  );
}

function RowActions({
  equipmentId,
  revision,
  openDraftExists,
}: {
  equipmentId: string;
  revision: RevisionSummary;
  openDraftExists: boolean;
}) {
  const { canEdit } = usePermissions();
  const { scopedHref } = useSelection();
  const navigate = useNavigate();
  const action = useRevisionAction(equipmentId);
  const [discardOpen, setDiscardOpen] = useState(false);
  const fileBase = `MDS_${revision.label.replace(/[^A-Za-z0-9]+/g, "_")}`;

  return (
    <div className="flex flex-col items-start gap-1.5">
      <div className="flex flex-wrap items-start gap-1.5">
        <Link
          to={scopedHref(`/review?revision=${revision.id}`)}
          className="inline-flex h-7 items-center gap-1.5 rounded-md bg-accent px-2.5 text-xs font-medium text-white hover:bg-accent-hover"
        >
          <ClipboardCheck aria-hidden className="size-3.5" />
          {revision.state === "draft" ? "Review" : "Open"}
        </Link>
        <ExportButton
          path={`/mds-revisions/${revision.id}/export`}
          query={{ format: "xlsx" }}
          fallbackName={`${fileBase}.xlsx`}
          label="Excel"
        />
        <ExportButton
          path={`/mds-revisions/${revision.id}/export`}
          query={{ format: "pdf" }}
          fallbackName={`${fileBase}.pdf`}
          label="PDF"
        />
        {revision.state === "draft" && canEdit && (
          <Button size="sm" variant="ghost" onClick={() => setDiscardOpen(true)}>
            <Trash2 aria-hidden className="size-3.5" />
            Discard
          </Button>
        )}
        {revision.state === "approved" && (
          <>
            <IssueControl equipmentId={equipmentId} revision={revision} />
            <Button
              size="sm"
              variant="secondary"
              disabled={!canEdit || openDraftExists}
              loading={action.isPending && action.variables?.action === "new-draft"}
              onClick={() =>
                action.mutate(
                  { rid: revision.id, action: "new-draft" },
                  { onSuccess: (rev) => navigate(scopedHref(`/review?revision=${rev.id}`)) },
                )
              }
            >
              <CopyPlus aria-hidden className="size-3.5" />
              New draft from approved
            </Button>
          </>
        )}
      </div>
      {revision.state === "approved" && canEdit && openDraftExists && (
        <DisabledReason>New draft unavailable: a draft or in-review revision already exists.</DisabledReason>
      )}
      {action.error && action.variables?.action === "new-draft" && (
        <ProblemAlert error={action.error} title="New draft not created" />
      )}
      <ConfirmDialog
        open={discardOpen}
        onClose={() => setDiscardOpen(false)}
        title={`Discard ${revision.label}`}
        description="The draft is kept for the audit history but can no longer be edited or submitted."
        confirmLabel="Discard draft"
        tone="danger"
        reasonMinLength={5}
        onConfirm={(reason) => action.mutateAsync({ rid: revision.id, action: "discard", body: { reason } })}
      />
    </div>
  );
}

export function RevisionTable({ equipmentId, mds }: { equipmentId: string; mds: MdsOverview }) {
  const openDraftExists = mds.revisions.some((r) => r.state === "draft" || r.state === "in_review");
  return (
    <Table>
      <THead>
        <tr>
          <TH>Revision</TH>
          <TH>State</TH>
          <TH>Created</TH>
          <TH>Approved</TH>
          <TH>Actions</TH>
        </tr>
      </THead>
      <TBody>
        {mds.revisions.map((r) => (
          <TR key={r.id}>
            <TD className="font-medium">
              {r.label}
              {r.id === mds.current_revision_id && <span className="ml-2 text-xs text-muted">(current)</span>}
            </TD>
            <TD>
              <StatusBadge kind="revision" value={r.state} />
            </TD>
            <TD className="text-slate-600">{formatDateTime(r.created_at)}</TD>
            <TD className="text-slate-600">
              {r.approved_at ? (
                <>
                  {formatDateTime(r.approved_at)}
                  <span className="block text-xs">by {r.approved_by_name ?? "–"}</span>
                </>
              ) : (
                "–"
              )}
            </TD>
            <TD>
              <RowActions equipmentId={equipmentId} revision={r} openDraftExists={openDraftExists} />
            </TD>
          </TR>
        ))}
      </TBody>
    </Table>
  );
}
