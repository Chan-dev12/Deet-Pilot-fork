import { FolderKanban } from "lucide-react";
import { Link } from "react-router";
import { useProjects } from "@/api/hooks";
import { usePermissions } from "@/app/auth";
import { useSelection } from "@/app/context";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { Badge, Card, CardBody, CardHeader, EmptyState, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { formatDateTime } from "@/lib/format";
import { CreateProjectForm } from "./CreateProjectForm";
import { hpLabel } from "./UnitPolicyField";

export function ProjectsPage() {
  const query = useProjects();
  const { canEdit } = usePermissions();
  const { projectId, selectProject } = useSelection();

  return (
    <>
      <PageHeader title="Projects" breadcrumb={false} description="Each project holds equipment, documents and its unit policy." />
      <div className="grid grid-cols-3 gap-5">
        <Card className={canEdit ? "col-span-2" : "col-span-3"}>
          <CardHeader title="All projects" />
          <QueryState query={query} loadingLabel="Loading projects…">
            {(projects) =>
              projects.length === 0 ? (
                <EmptyState icon={FolderKanban} title="No projects yet">
                  {canEdit
                    ? "Create the first project with the form on the right."
                    : "An engineer needs to create a project first."}
                </EmptyState>
              ) : (
                <Table>
                  <THead>
                    <tr>
                      <TH>Code</TH>
                      <TH>Name</TH>
                      <TH>Client</TH>
                      <TH className="text-right">Equipment</TH>
                      <TH className="text-right">Documents</TH>
                      <TH>HP policy</TH>
                      <TH>Created</TH>
                    </tr>
                  </THead>
                  <TBody>
                    {projects.map((p) => (
                      <TR key={p.id} className={p.id === projectId ? "bg-accent-soft/50" : undefined}>
                        <TD className="font-medium">
                          <Link
                            to={`/projects/${p.id}?project=${encodeURIComponent(p.id)}`}
                            className="text-accent hover:underline"
                          >
                            {p.code}
                          </Link>
                          {p.id === projectId && (
                            <Badge tone="accent" className="ml-2">
                              Selected
                            </Badge>
                          )}
                        </TD>
                        <TD>{p.name}</TD>
                        <TD>{p.client ?? "–"}</TD>
                        <TD className="text-right tabular-nums">{p.equipment_count}</TD>
                        <TD className="text-right tabular-nums">{p.document_count}</TD>
                        <TD className="text-xs text-slate-600">{hpLabel(p.settings?.hp_means)}</TD>
                        <TD className="whitespace-nowrap text-slate-600">{formatDateTime(p.created_at)}</TD>
                      </TR>
                    ))}
                  </TBody>
                </Table>
              )
            }
          </QueryState>
        </Card>
        {canEdit && (
          <Card>
            <CardHeader title="New project" />
            <CardBody>
              <CreateProjectForm onCreated={(p) => selectProject(p.id)} />
            </CardBody>
          </Card>
        )}
      </div>
    </>
  );
}
