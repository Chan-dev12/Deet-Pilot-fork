import { FileSearch } from "lucide-react";
import { useConflicts, useExtractedFields, useSystemConfig } from "@/api/hooks";
import type { ExtractedField } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { Card, CardHeader, EmptyState } from "@/components/ui";
import { humanize } from "@/lib/format";
import { ConflictsPanel } from "./ConflictsPanel";
import { FieldTable } from "./FieldTable";

function groupFields(fields: ExtractedField[], order: { key: string; name: string }[]) {
  const groups = new Map<string, ExtractedField[]>();
  for (const f of fields) {
    const key = f.group_key ?? "ungrouped";
    const list = groups.get(key) ?? [];
    list.push(f);
    groups.set(key, list);
  }
  const known = order.filter((g) => groups.has(g.key)).map((g) => ({ ...g, fields: groups.get(g.key)! }));
  const unknown = [...groups.keys()]
    .filter((k) => !order.some((g) => g.key === k))
    .map((k) => ({ key: k, name: humanize(k), fields: groups.get(k)! }));
  return [...known, ...unknown];
}

function Extraction({ equipmentId }: { equipmentId: string }) {
  const { canEdit } = usePermissions();
  const fields = useExtractedFields(equipmentId);
  const conflicts = useConflicts(equipmentId);
  const config = useSystemConfig();
  const resolvedConflictKeys = new Set(
    (conflicts.data ?? []).filter((c) => c.status === "resolved").map((c) => c.field_key),
  );
  const order = [...(config.data?.schema?.groups ?? config.data?.groups ?? [])].sort((a, b) => (a.order ?? 0) - (b.order ?? 0));

  return (
    <div className="space-y-5">
      <QueryState query={conflicts} loadingLabel="Loading conflicts…">
        {(list) => <ConflictsPanel equipmentId={equipmentId} conflicts={list} canEdit={canEdit} />}
      </QueryState>
      <QueryState query={fields} loadingLabel="Loading extracted fields…">
        {(list) =>
          list.length === 0 ? (
            <Card>
              <EmptyState icon={FileSearch} title="No extracted fields yet">
                Upload a PDS in Document Library. Extraction runs automatically and the values appear here.
              </EmptyState>
            </Card>
          ) : (
            <div className="space-y-4">
              {groupFields(list, order).map((g) => (
                <Card key={g.key}>
                  <CardHeader title={g.name} description={`${g.fields.length} value${g.fields.length > 1 ? "s" : ""}`} />
                  <FieldTable fields={g.fields} resolvedConflictKeys={resolvedConflictKeys} />
                </Card>
              ))}
            </div>
          )
        }
      </QueryState>
    </div>
  );
}

export function ExtractionPage() {
  return (
    <>
      <PageHeader
        title="PDS Extraction"
        description="Every value keeps its original text, unit and source. Normalised values are stored separately; ambiguous units are never converted."
      />
      <RequireSelection equipment>{({ equipmentId }) => <Extraction equipmentId={equipmentId!} />}</RequireSelection>
    </>
  );
}
