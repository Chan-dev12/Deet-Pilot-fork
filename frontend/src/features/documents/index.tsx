import { useState } from "react";
import { BookOpen } from "lucide-react";
import { useDocuments, useProjectEquipment } from "@/api/hooks";
import { usePermissions } from "@/app/auth";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { Card, CardBody, CardHeader, EmptyState, Select } from "@/components/ui";
import { DocumentTable } from "./DocumentTable";
import { UploadForm } from "./UploadForm";

function Library({ projectId, equipmentId }: { projectId: string; equipmentId: string | null }) {
  const { canEdit } = usePermissions();
  const [scope, setScope] = useState<"equipment" | "project">("equipment");
  const effectiveScope = equipmentId ? scope : "project";
  const equipment = useProjectEquipment(projectId);
  const documents = useDocuments(projectId, effectiveScope === "equipment" && equipmentId ? { equipment_id: equipmentId } : {});
  const tags = Object.fromEntries((equipment.data ?? []).map((e) => [e.id, e.tag]));

  return (
    <div className="grid grid-cols-3 gap-5">
      <Card className={canEdit ? "col-span-2" : "col-span-3"}>
        <CardHeader
          title="Documents"
          description="Originals are immutable. Removal is soft and needs a reason."
          actions={
            <label className="flex items-center gap-2 text-xs text-slate-600">
              Show
              <Select
                className="h-8 w-52"
                value={effectiveScope}
                onChange={(e) => setScope(e.target.value as "equipment" | "project")}
              >
                <option value="equipment" disabled={!equipmentId}>
                  Selected equipment only
                </option>
                <option value="project">All project documents</option>
              </Select>
            </label>
          }
        />
        <QueryState query={documents} loadingLabel="Loading documents…">
          {(docs) =>
            docs.length === 0 ? (
              <EmptyState icon={BookOpen} title="No documents yet">
                {canEdit
                  ? "Upload a PDS (.xlsx or .pdf) with the form on the right; extraction starts automatically."
                  : "An engineer needs to upload a PDS first."}
              </EmptyState>
            ) : (
              <DocumentTable projectId={projectId} documents={docs} equipmentTags={tags} canEdit={canEdit} />
            )
          }
        </QueryState>
      </Card>
      {canEdit && (
        <Card>
          <CardHeader title="Upload document" />
          <CardBody>
            <UploadForm
              key={equipmentId ?? "none"}
              projectId={projectId}
              equipment={equipment.data ?? []}
              defaultEquipmentId={equipmentId}
            />
          </CardBody>
        </Card>
      )}
    </div>
  );
}

export function DocumentLibraryPage() {
  return (
    <>
      <PageHeader
        title="Document Library"
        description="Upload process data sheets and specifications. Each upload starts a rule-based or local-AI extraction job."
      />
      <RequireSelection>
        {({ projectId, equipmentId }) => <Library projectId={projectId} equipmentId={equipmentId} />}
      </RequireSelection>
    </>
  );
}
