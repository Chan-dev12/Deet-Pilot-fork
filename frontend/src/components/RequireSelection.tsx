import type { ReactNode } from "react";
import { FolderKanban, Wrench } from "lucide-react";
import { Link } from "react-router";
import { useSelection } from "@/app/context";
import { Card, EmptyState } from "@/components/ui";

/** Shows guidance instead of `children` until a project (and optionally equipment) is selected. */
export function RequireSelection({
  equipment = false,
  children,
}: {
  equipment?: boolean;
  children: (sel: { projectId: string; equipmentId: string | null }) => ReactNode;
}) {
  const { projectId, equipmentId, scopedHref } = useSelection();
  if (!projectId) {
    return (
      <Card>
        <EmptyState
          icon={FolderKanban}
          title="Select a project"
          action={
            <Link to="/projects" className="text-sm font-medium text-accent hover:underline">
              Go to Projects
            </Link>
          }
        >
          Choose a project in the top bar, or create one in Projects.
        </EmptyState>
      </Card>
    );
  }
  if (equipment && !equipmentId) {
    return (
      <Card>
        <EmptyState
          icon={Wrench}
          title="Select an equipment item"
          action={
            <Link to={scopedHref("/equipment")} className="text-sm font-medium text-accent hover:underline">
              Go to Equipment
            </Link>
          }
        >
          Choose an equipment tag in the top bar, or add one in Equipment.
        </EmptyState>
      </Card>
    );
  }
  return <>{children({ projectId, equipmentId })}</>;
}
