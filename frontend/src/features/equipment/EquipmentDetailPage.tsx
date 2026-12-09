import { useEffect, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import { useEquipment } from "@/api/hooks";
import { useSelection } from "@/app/context";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { WorkflowStages } from "@/components/WorkflowStages";
import { Card, CardBody, CardHeader, StatusBadge } from "@/components/ui";
import { formatDateTime, humanize } from "@/lib/format";

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-sm text-ink">{children}</dd>
    </div>
  );
}

export function EquipmentDetailPage() {
  const { equipmentId = "" } = useParams();
  const selection = useSelection();
  const query = useEquipment(equipmentId);
  const eq = query.data;

  // Opening an equipment page selects it (and its project) in the top bar.
  useEffect(() => {
    if (eq && (selection.projectId !== eq.project_id || selection.equipmentId !== eq.id)) {
      selection.selectProject(eq.project_id, eq.id);
    }
  }, [eq, selection]);

  return (
    <QueryState query={query} loadingLabel="Loading equipment…">
      {(e) => (
        <>
          <PageHeader title={e.tag} description={e.service ?? undefined} />
          <div className="space-y-5">
            <Card>
              <CardHeader
                title="Workflow"
                description="PDS Extraction → MDS Generation → Engineer Review → Vendor Compliance → TBE & Bid Outputs"
              />
              <CardBody>
                <WorkflowStages equipmentId={e.id} />
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Summary" />
              <CardBody>
                <dl className="grid grid-cols-4 gap-4">
                  <Fact label="Project">{e.project_code}</Fact>
                  <Fact label="Equipment type">{humanize(e.equipment_type)}</Fact>
                  <Fact label="Service">{e.service ?? "–"}</Fact>
                  <Fact label="Created">{formatDateTime(e.created_at)}</Fact>
                  <Fact label="MDS">
                    {e.mds_state ? (
                      <StatusBadge kind="revision" value={e.mds_state} label={e.mds_label ?? undefined} />
                    ) : (
                      "No MDS yet"
                    )}
                  </Fact>
                  <Fact label="Documents">
                    <Link to={selection.scopedHref("/documents")} className="text-accent hover:underline">
                      {e.document_count}
                    </Link>
                  </Fact>
                  <Fact label="Vendor offers">
                    <Link to={selection.scopedHref("/compliance")} className="text-accent hover:underline">
                      {e.offer_count}
                    </Link>
                  </Fact>
                  <Fact label="TBE">
                    {e.tbe_state ? <StatusBadge kind="tbe" value={e.tbe_state} /> : "No TBE yet"}
                  </Fact>
                </dl>
              </CardBody>
            </Card>
          </div>
        </>
      )}
    </QueryState>
  );
}
