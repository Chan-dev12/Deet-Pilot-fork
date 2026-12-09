// Engineer Review: every MDS value checked against its source before approval (P1, P6).
// Opens ?revision=<id> when given, otherwise the selected equipment's current revision.
import { ClipboardCheck } from "lucide-react";
import { Link, useSearchParams } from "react-router";
import { useMds } from "@/api/hooks";
import { useSelection } from "@/app/context";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { Card, EmptyState } from "@/components/ui";
import { ReviewWorkspace } from "./ReviewWorkspace";

function CurrentRevision({ equipmentId, onSwitch }: { equipmentId: string; onSwitch: (rid: string) => void }) {
  const mds = useMds(equipmentId);
  const { scopedHref } = useSelection();
  return (
    <QueryState query={mds}>
      {(m) =>
        m.current_revision_id ? (
          <ReviewWorkspace revisionId={m.current_revision_id} onSwitch={onSwitch} />
        ) : (
          <Card>
            <EmptyState
              icon={ClipboardCheck}
              title="No MDS revision to review"
              action={
                <Link to={scopedHref("/mds")} className="text-sm font-medium text-accent hover:underline">
                  Go to MDS Generation
                </Link>
              }
            >
              Create an MDS draft from the extracted PDS values first.
            </EmptyState>
          </Card>
        )
      }
    </QueryState>
  );
}

export function ReviewPage() {
  const [params, setParams] = useSearchParams();
  const revisionId = params.get("revision");
  const switchRevision = (rid: string) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set("revision", rid);
      return next;
    });
  return (
    <>
      <PageHeader
        title="Engineer Review"
        description="Check every MDS value against its source document, correct or confirm it, then submit the revision for approval by a different approver."
      />
      {revisionId ? (
        <ReviewWorkspace revisionId={revisionId} onSwitch={switchRevision} />
      ) : (
        <RequireSelection equipment>
          {({ equipmentId }) => <CurrentRevision equipmentId={equipmentId!} onSwitch={switchRevision} />}
        </RequireSelection>
      )}
    </>
  );
}
