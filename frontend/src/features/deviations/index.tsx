// Deviation Register: one record per Deviating item of each offer's current run. Severity is
// proposed from configuration (DA-009) and must be confirmed by an engineer before the TBE ranks.
import { useState } from "react";
import { CheckCircle2, CircleDashed, ShieldCheck, TriangleAlert } from "lucide-react";
import { useConfirmSeverity, useDeviations } from "@/api/hooks";
import type { Deviation } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { RegistersExport } from "@/components/common";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { Badge, Button, Card, CardHeader, EmptyState, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { ConfirmSeverityDialog } from "./ConfirmSeverityDialog";

function DeviationRow({ equipmentId, d }: { equipmentId: string; d: Deviation }) {
  const { canEdit } = usePermissions();
  const confirm = useConfirmSeverity(equipmentId);
  const [open, setOpen] = useState(false);
  return (
    <TR>
      <TD className="font-mono text-xs whitespace-nowrap">{d.number}</TD>
      <TD className="font-medium">{d.vendor_name}</TD>
      <TD>{d.title}</TD>
      <TD className="font-mono text-xs">{d.required_display ?? "–"}</TD>
      <TD className="font-mono text-xs">{d.offered_display ?? "–"}</TD>
      <TD className="max-w-sm text-xs">
        {d.description}
        {d.engineer_comment && (
          <span className="mt-1 block text-slate-600">
            <span className="font-semibold">Engineer:</span> {d.engineer_comment}
          </span>
        )}
      </TD>
      <TD>
        <StatusBadge kind="severity" value={d.proposed_severity} />
      </TD>
      <TD className="min-w-36">
        {d.severity_confirmed ? (
          <>
            <StatusBadge kind="severity" value={d.severity} />
            <Badge tone="ok" className="mt-1">
              <CheckCircle2 aria-hidden className="size-3.5" />
              Confirmed{d.confirmed_by_name ? ` · ${d.confirmed_by_name}` : ""}
            </Badge>
          </>
        ) : (
          <Badge tone="warn">
            <CircleDashed aria-hidden className="size-3.5" />
            Not confirmed
          </Badge>
        )}
        {canEdit && d.status === "open" && (
          <Button size="sm" variant="secondary" className="mt-1.5" onClick={() => setOpen(true)}>
            <ShieldCheck aria-hidden className="size-3.5" />
            {d.severity_confirmed ? "Change severity" : "Confirm severity"}
          </Button>
        )}
        <ConfirmSeverityDialog
          deviation={d}
          open={open}
          onClose={() => setOpen(false)}
          onSubmit={(severity, comment) => confirm.mutateAsync({ did: d.id, severity, comment })}
        />
      </TD>
      <TD>
        <StatusBadge kind="deviation" value={d.status} />
      </TD>
    </TR>
  );
}

function Deviations({ equipmentId }: { equipmentId: string }) {
  const query = useDeviations(equipmentId);
  return (
    <Card>
      <CardHeader
        title="Deviation register"
        description="Every Deviating item creates a record. Severity is proposed from configuration (DA-009, demonstration assumption) and confirmed by an engineer."
      />
      <QueryState query={query} loadingLabel="Loading deviations…">
        {(rows) =>
          rows.length === 0 ? (
            <EmptyState icon={TriangleAlert} title="No deviations recorded">
              Deviations appear when a compliance run classifies an item as Deviating.
            </EmptyState>
          ) : (
            <Table>
              <THead>
                <tr>
                  <TH>No.</TH>
                  <TH>Vendor</TH>
                  <TH>Item</TH>
                  <TH>Required</TH>
                  <TH>Offered</TH>
                  <TH>Description</TH>
                  <TH>Proposed severity</TH>
                  <TH>Severity</TH>
                  <TH>Status</TH>
                </tr>
              </THead>
              <TBody>
                {rows.map((d) => (
                  <DeviationRow key={d.id} equipmentId={equipmentId} d={d} />
                ))}
              </TBody>
            </Table>
          )
        }
      </QueryState>
    </Card>
  );
}

export function DeviationsPage() {
  return (
    <>
      <PageHeader
        title="Deviation Register"
        description="Deviations from the approved MDS, per vendor offer."
        actions={<RegistersExport />}
      />
      <RequireSelection equipment>{({ equipmentId }) => <Deviations equipmentId={equipmentId!} />}</RequireSelection>
    </>
  );
}
