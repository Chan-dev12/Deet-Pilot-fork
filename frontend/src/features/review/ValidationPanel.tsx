// Deterministic validation rule results for the revision (rules with approval_status `proposed`
// never run, P9). Re-run is available on drafts for engineers.
import { RefreshCw } from "lucide-react";
import { useRevisionAction } from "@/api/hooks";
import type { Revision } from "@/api/types";
import { ProblemAlert } from "@/components/common";
import { Button, Card, CardHeader, EmptyState, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";

export function ValidationPanel({
  revision,
  equipmentId,
  editable,
}: {
  revision: Revision;
  equipmentId: string;
  editable: boolean;
}) {
  const action = useRevisionAction(equipmentId);
  const rows = revision.validation;
  return (
    <Card>
      <CardHeader
        title="Validation"
        description="Deterministic rule checks on the MDS values (Python, no AI)."
        actions={
          editable && (
            <Button
              size="sm"
              variant="secondary"
              loading={action.isPending}
              onClick={() => action.mutate({ rid: revision.id, action: "validate" })}
            >
              <RefreshCw aria-hidden className="size-3.5" />
              Re-run validation
            </Button>
          )
        }
      />
      {action.error && (
        <div className="p-3">
          <ProblemAlert error={action.error} title="Validation not run" />
        </div>
      )}
      {rows.length === 0 ? (
        <EmptyState title="No rule results">No approved validation rule applied to this revision.</EmptyState>
      ) : (
        <Table>
          <THead>
            <tr>
              <TH>Rule</TH>
              <TH>Outcome</TH>
              <TH>Severity</TH>
              <TH>Message</TH>
              <TH>Expected</TH>
              <TH>Actual</TH>
              <TH>Approval</TH>
            </tr>
          </THead>
          <TBody>
            {rows.map((r, i) => (
              // One rule can apply to several fields (e.g. VAL-POS-001), so rule_id alone is not unique.
              <TR key={`${r.rule_id}:${r.field_keys.join(",")}:${i}`}>
                <TD className="font-mono text-xs whitespace-nowrap">
                  {r.rule_id}
                  {r.reference && <span className="block text-xxs text-muted">{r.reference}</span>}
                </TD>
                <TD>
                  <StatusBadge kind="outcome" value={r.outcome} />
                </TD>
                <TD>
                  <StatusBadge kind="rule_severity" value={r.severity} />
                </TD>
                <TD className="max-w-md text-xs">{r.message}</TD>
                <TD className="font-mono text-xs">{r.expected ?? "–"}</TD>
                <TD className="font-mono text-xs">{r.actual ?? "–"}</TD>
                <TD>
                  <StatusBadge kind="approval" value={r.approval_status} />
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
      )}
    </Card>
  );
}
