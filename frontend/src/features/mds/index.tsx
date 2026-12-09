// MDS Generation: revisions of the equipment's Mechanical Data Sheet, draft creation, exports and
// revision lifecycle actions (D11). Field-level review happens in Engineer Review.
import { FilePlus2, FileSpreadsheet } from "lucide-react";
import { useNavigate } from "react-router";
import { useCreateDraft, useMds } from "@/api/hooks";
import type { MdsOverview } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { useSelection } from "@/app/context";
import { DisabledReason, ProblemAlert } from "@/components/common";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { Alert, Button, Card, CardHeader, EmptyState } from "@/components/ui";
import { RevisionTable } from "./RevisionTable";

export const TEMPLATE_LABEL = "DEMONSTRATION TEMPLATE – not an industry-approved standard";

function hasOpenDraft(mds: MdsOverview): boolean {
  return mds.revisions.some((r) => r.state === "draft" || r.state === "in_review");
}

function CreateDraft({ equipmentId, mds }: { equipmentId: string; mds: MdsOverview }) {
  const { canEdit } = usePermissions();
  const { scopedHref } = useSelection();
  const navigate = useNavigate();
  const create = useCreateDraft(equipmentId);
  const blocked = hasOpenDraft(mds);
  return (
    <div className="space-y-2">
      <Button
        disabled={!canEdit || blocked}
        loading={create.isPending}
        onClick={() =>
          create.mutate(undefined, {
            onSuccess: (rev) => navigate(scopedHref(`/review?revision=${rev.id}`)),
          })
        }
      >
        <FilePlus2 aria-hidden className="size-4" />
        Create draft from extracted data
      </Button>
      {!canEdit && <DisabledReason>Engineer role required.</DisabledReason>}
      {canEdit && blocked && (
        <DisabledReason>A draft or in-review revision already exists; finish or discard it first.</DisabledReason>
      )}
      {create.error && <ProblemAlert error={create.error} title="Draft not created" />}
    </div>
  );
}

function MdsBody({ equipmentId }: { equipmentId: string }) {
  const query = useMds(equipmentId);
  return (
    <QueryState query={query} loadingLabel="Loading MDS…">
      {(mds) => (
        <div className="space-y-4">
          <Alert tone="warn" title={TEMPLATE_LABEL}>
            The built-in MDS layout is a labelled demonstration template (D17). Drafts and unissued
            revisions export with the watermark “DRAFT – NOT FOR VENDOR RELEASE”. Only an approved
            revision that has been <strong>issued for enquiry</strong> exports without it.
          </Alert>
          <Card>
            <CardHeader
              title="MDS revisions"
              description="Draft N is built from the current extracted PDS fields. Approved revisions are immutable; changes go into a new draft."
            />
            <div className="border-b border-line p-4">
              <CreateDraft equipmentId={equipmentId} mds={mds} />
            </div>
            {mds.revisions.length === 0 ? (
              <EmptyState icon={FileSpreadsheet} title="No MDS revisions yet">
                Upload and extract a PDS in Document Library, check the values in PDS Extraction, then
                create the first draft here.
              </EmptyState>
            ) : (
              <RevisionTable equipmentId={equipmentId} mds={mds} />
            )}
          </Card>
        </div>
      )}
    </QueryState>
  );
}

export function MdsPage() {
  return (
    <>
      <PageHeader
        title="MDS Generation"
        description="Mechanical Data Sheet revisions for the selected equipment: create drafts, open them for engineer review, export and issue approved revisions."
      />
      <RequireSelection equipment>{({ equipmentId }) => <MdsBody equipmentId={equipmentId!} />}</RequireSelection>
    </>
  );
}
