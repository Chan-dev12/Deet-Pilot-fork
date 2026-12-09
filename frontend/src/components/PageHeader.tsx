import type { ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import { Link } from "react-router";
import { useEquipment, useProject } from "@/api/hooks";
import { useSelection } from "@/app/context";

/** Breadcrumb "Project › Equipment" for the current selection. */
export function SelectionBreadcrumb() {
  const { projectId, equipmentId, scopedHref } = useSelection();
  const project = useProject(projectId);
  const equipment = useEquipment(equipmentId);
  if (!projectId) return <span className="text-muted">No project selected</span>;
  return (
    <nav aria-label="Breadcrumb">
      <ol className="flex items-center gap-1 text-xs text-muted">
        <li>
          <Link to={scopedHref(`/projects/${projectId}`)} className="hover:text-accent hover:underline">
            {project.data ? `${project.data.code} · ${project.data.name}` : "Project"}
          </Link>
        </li>
        {equipmentId && (
          <>
            <li aria-hidden>
              <ChevronRight className="size-3" />
            </li>
            <li>
              <Link
                to={scopedHref(`/equipment/${equipmentId}`)}
                className="hover:text-accent hover:underline"
              >
                {equipment.data?.tag ?? "Equipment"}
              </Link>
            </li>
          </>
        )}
      </ol>
    </nav>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  breadcrumb = true,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  breadcrumb?: boolean;
}) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0 space-y-1">
        {breadcrumb && <SelectionBreadcrumb />}
        <h1 className="text-xl font-semibold text-ink">{title}</h1>
        {description && <p className="max-w-3xl text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </header>
  );
}
