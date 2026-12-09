import { Wrench } from "lucide-react";
import { useProjectEquipment } from "@/api/hooks";
import { usePermissions } from "@/app/auth";
import { useSelection } from "@/app/context";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { Card, CardBody, CardHeader, EmptyState } from "@/components/ui";
import { CreateEquipmentForm } from "./CreateEquipmentForm";
import { EquipmentTable } from "./EquipmentTable";

function EquipmentList({ projectId }: { projectId: string }) {
  const { canEdit } = usePermissions();
  const { selectEquipment } = useSelection();
  const query = useProjectEquipment(projectId);
  return (
    <div className="grid grid-cols-3 gap-5">
      <Card className={canEdit ? "col-span-2" : "col-span-3"}>
        <CardHeader title="Equipment in this project" />
        <QueryState query={query} loadingLabel="Loading equipment…">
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
            <CreateEquipmentForm projectId={projectId} onCreated={(eq) => selectEquipment(eq.id)} />
          </CardBody>
        </Card>
      )}
    </div>
  );
}

export function EquipmentPage() {
  return (
    <>
      <PageHeader title="Equipment" description="Centrifugal pump tags in the selected project, with MDS, vendor offer and TBE state." />
      <RequireSelection>{({ projectId }) => <EquipmentList projectId={projectId} />}</RequireSelection>
    </>
  );
}
