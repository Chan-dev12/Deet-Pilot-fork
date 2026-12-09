import { useState } from "react";
import { History } from "lucide-react";
import { useAudit } from "@/api/hooks";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { useSelection } from "@/app/context";
import { Button, Card, CardHeader, EmptyState, FormField, Input, Select } from "@/components/ui";
import { AuditTable } from "./AuditTable";

const PAGE_SIZE = 50;

export function AuditPage() {
  const { projectId } = useSelection();
  const [scope, setScope] = useState<"project" | "all">("project");
  const [entityType, setEntityType] = useState("");
  const [offset, setOffset] = useState(0);
  const effectiveScope = projectId ? scope : "all";
  const filters = {
    project_id: effectiveScope === "project" ? (projectId ?? undefined) : undefined,
    entity_type: entityType.trim() || undefined,
    limit: PAGE_SIZE,
    offset,
  };
  const query = useAudit(filters);

  return (
    <>
      <PageHeader
        title="Audit History"
        description="Every state change is recorded with actor, action, before/after and reason. Audit rows cannot be edited or deleted."
      />
      <Card>
        <CardHeader
          title="Filters"
          actions={
            <div className="flex items-end gap-3">
              <FormField label="Scope">
                {(props) => (
                  <Select
                    {...props}
                    className="w-48"
                    value={effectiveScope}
                    onChange={(e) => {
                      setScope(e.target.value as "project" | "all");
                      setOffset(0);
                    }}
                  >
                    <option value="project" disabled={!projectId}>
                      Selected project
                    </option>
                    <option value="all">All projects</option>
                  </Select>
                )}
              </FormField>
              <FormField label="Entity type">
                {(props) => (
                  <Input
                    {...props}
                    className="w-52"
                    placeholder="e.g. mds_revision"
                    value={entityType}
                    onChange={(e) => {
                      setEntityType(e.target.value);
                      setOffset(0);
                    }}
                  />
                )}
              </FormField>
            </div>
          }
        />
        <QueryState query={query} loadingLabel="Loading audit history…">
          {(page) =>
            page.items.length === 0 ? (
              <EmptyState icon={History} title="No audit entries match">
                Change the filters, or perform an action (upload, correction, approval) to record one.
              </EmptyState>
            ) : (
              <>
                <AuditTable entries={page.items} />
                <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-xs text-muted">
                  <span>
                    {offset + 1}–{offset + page.items.length} of {page.total}
                  </span>
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={offset === 0}
                      onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                    >
                      Previous
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={offset + PAGE_SIZE >= page.total}
                      onClick={() => setOffset(offset + PAGE_SIZE)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              </>
            )
          }
        </QueryState>
      </Card>
    </>
  );
}
