// Clarifications: template-generated questions per vendor, from each offer's current compliance run.
// The wording comes from approved templates filled with approved MDS values (no AI rephrasing).
import { MessageSquareText } from "lucide-react";
import { useClarifications, useUpdateClarification } from "@/api/hooks";
import type { Clarification, ClarificationStatus } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { ProblemAlert, RegistersExport } from "@/components/common";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { Alert, Card, CardHeader, EmptyState, Select, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";

const STATUSES: { value: ClarificationStatus; label: string }[] = [
  { value: "draft", label: "Draft" },
  { value: "issued", label: "Issued" },
  { value: "closed", label: "Closed" },
];

function StatusControl({ equipmentId, c }: { equipmentId: string; c: Clarification }) {
  const { canEdit } = usePermissions();
  const update = useUpdateClarification(equipmentId);
  return (
    <div className="space-y-1">
      <StatusBadge kind="clarification" value={c.status} />
      {canEdit && (
        <Select
          aria-label={`Status of the ${c.title} question to ${c.vendor_name}`}
          className="h-7 w-28 text-xs"
          value={c.status}
          disabled={update.isPending}
          onChange={(e) => update.mutate({ cid: c.id, status: e.target.value as ClarificationStatus })}
        >
          {STATUSES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </Select>
      )}
      {update.error && <ProblemAlert error={update.error} title="Status not changed" />}
    </div>
  );
}

function VendorGroup({ equipmentId, vendor, rows }: { equipmentId: string; vendor: string; rows: Clarification[] }) {
  const needed = rows.filter((r) => r.needed).length;
  return (
    <Card>
      <CardHeader title={vendor} description={`${needed} question${needed === 1 ? "" : "s"} needed · ${rows.length} items`} />
      <Table>
        <THead>
          <tr>
            <TH>Requirement</TH>
            <TH>Result</TH>
            <TH>Question</TH>
            <TH>Needed</TH>
            <TH>Status</TH>
          </tr>
        </THead>
        <TBody>
          {rows.map((c) => (
            <TR key={c.id}>
              <TD className="font-medium">{c.title}</TD>
              <TD>
                <StatusBadge kind="classification" value={c.classification} />
              </TD>
              <TD className="max-w-2xl">{c.needed ? c.text : <span className="text-muted">{c.text || "No question needed"}</span>}</TD>
              <TD className="text-xs">{c.needed ? "Yes" : "No"}</TD>
              <TD>
                <StatusControl equipmentId={equipmentId} c={c} />
              </TD>
            </TR>
          ))}
        </TBody>
      </Table>
    </Card>
  );
}

function Clarifications({ equipmentId }: { equipmentId: string }) {
  const query = useClarifications(equipmentId);
  return (
    <QueryState query={query} loadingLabel="Loading clarifications…">
      {(rows) => {
        if (rows.length === 0) {
          return (
            <Card>
              <EmptyState icon={MessageSquareText} title="No clarifications yet">
                Questions are generated when a vendor offer's compliance run finds unclear, missing or deviating items.
              </EmptyState>
            </Card>
          );
        }
        const byVendor = new Map<string, Clarification[]>();
        for (const c of rows) byVendor.set(c.vendor_name, [...(byVendor.get(c.vendor_name) ?? []), c]);
        return (
          <div className="space-y-4">
            <Alert tone="info">Template-generated from approved MDS values (no AI rephrasing).</Alert>
            {Array.from(byVendor, ([vendor, list]) => (
              <VendorGroup key={vendor} equipmentId={equipmentId} vendor={vendor} rows={list} />
            ))}
          </div>
        );
      }}
    </QueryState>
  );
}

export function ClarificationsPage() {
  return (
    <>
      <PageHeader
        title="Clarifications"
        description="Questions to vendors, worded from approved templates only (no AI rephrasing)."
        actions={<RegistersExport />}
      />
      <RequireSelection equipment>{({ equipmentId }) => <Clarifications equipmentId={equipmentId!} />}</RequireSelection>
    </>
  );
}
