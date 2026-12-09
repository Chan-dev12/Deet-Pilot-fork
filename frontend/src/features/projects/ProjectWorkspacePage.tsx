import { useEffect } from "react";
import { BookOpen, Wrench } from "lucide-react";
import { Link, useParams } from "react-router";
import { useDocuments, useProject, useProjectEquipment } from "@/api/hooks";
import { usePermissions } from "@/app/auth";
import { useSelection } from "@/app/context";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { WorkflowStages } from "@/components/WorkflowStages";
import { Card, CardBody, CardHeader, EmptyState } from "@/components/ui";
import { DocumentTable } from "@/features/documents/DocumentTable";
import { CreateEquipmentForm } from "@/features/equipment/CreateEquipmentForm";
import { EquipmentTable } from "@/features/equipment/EquipmentTable";
import { hpLabel } from "./UnitPolicyField";

export function ProjectWorkspacePage() {
  const { projectId = "" } = useParams();
  const selection = useSelection();
  const { canEdit } = usePermissions();
  const project = useProject(projectId);
  const equipment = useProjectEquipment(projectId);
  const documents = useDocuments(projectId);

  // Opening a workspace makes it the selected project (only once it is known to exist).
  const loadedId = project.data?.id;
  useEffect(() => {
    if (loadedId && selection.projectId !== loadedId) selection.selectProject(loadedId);
  }, [loadedId, selection]);

  const selectedEquipment = equipment.data?.find((e) => e.id === selection.equipmentId) ?? null;
  const tags = Object.fromEntries((equipment.data ?? []).map((e) => [e.id, e.tag]));

  return (
    <QueryState query={project} loadingLabel="Loading project…">
      {(p) => (
        <>
          <PageHeader
            title={`${p.code} · ${p.name}`}
            description={
              <>
                {p.client ? `Client: ${p.client}. ` : ""}
                {p.description ?? ""} Unit policy (DA-015): {hpLabel(p.settings?.hp_means)}.
              </>
            }
          />
          <div className="space-y-5">
            <Card>
              <CardHeader
                title={selectedEquipment ? `Workflow · ${selectedEquipment.tag}` : "Workflow"}
                description="PDS Extraction → MDS Generation → Engineer Review → Vendor Compliance → TBE & Bid Outputs"
              />
              <CardBody>
                {selectedEquipment ? (
                  <WorkflowStages equipmentId={selectedEquipment.id} />
                ) : (
                  <p className="text-sm text-muted">Select an equipment item below to see its workflow.</p>
                )}
              </CardBody>
            </Card>

            <div className="grid grid-cols-3 gap-5">
              <Card className={canEdit ? "col-span-2" : "col-span-3"}>
                <CardHeader title="Equipment" />
                <QueryState query={equipment} loadingLabel="Loading equipment…">
                  {(items) =>
                    items.length === 0 ? (
                      <EmptyState icon={Wrench} title="No equipment yet">
                        {canEdit ? "Add the first pump tag with the form on the right." : "An engineer needs to add equipment."}
                      </EmptyState>
                    ) : (
                      <EquipmentTable items={items} />
                    )
                  }
                </QueryState>
              </Card>
              {canEdit && (
                <Card>
                  <CardHeader title="Add equipment" />
                  <CardBody>
                    <CreateEquipmentForm projectId={p.id} onCreated={(eq) => selection.selectEquipment(eq.id)} />
                  </CardBody>
                </Card>
              )}
            </div>

            <Card>
              <CardHeader
                title="Documents"
                actions={
                  <Link to={selection.scopedHref("/documents")} className="text-xs font-medium text-accent hover:underline">
                    Open Document Library
                  </Link>
                }
              />
              <QueryState query={documents} loadingLabel="Loading documents…">
                {(docs) =>
                  docs.length === 0 ? (
                    <EmptyState icon={BookOpen} title="No documents yet">
                      Upload a PDS in Document Library.
                    </EmptyState>
                  ) : (
                    <DocumentTable
                      projectId={p.id}
                      documents={docs}
                      equipmentTags={tags}
                      canEdit={canEdit}
                      showActions={false}
                    />
                  )
                }
              </QueryState>
            </Card>
          </div>
        </>
      )}
    </QueryState>
  );
}
