// Revision history: every engineer review action and approval step, oldest first.
import { useMdsHistory } from "@/api/hooks";
import { QueryState } from "@/components/QueryState";
import { Badge, Card, CardHeader, EmptyState, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { formatDateTime, humanize } from "@/lib/format";

export function HistoryPanel({ revisionId }: { revisionId: string }) {
  const history = useMdsHistory(revisionId);
  return (
    <Card>
      <CardHeader title="Revision history" description="Review actions and approval steps on this revision (also in Audit History)." />
      <QueryState query={history} loadingLabel="Loading history…">
        {(rows) =>
          rows.length === 0 ? (
            <EmptyState title="No review actions yet">Actions appear here as fields are reviewed.</EmptyState>
          ) : (
            <Table>
              <THead>
                <tr>
                  <TH>When</TH>
                  <TH>User</TH>
                  <TH>Kind</TH>
                  <TH>Action</TH>
                  <TH>Field</TH>
                  <TH>Reason / comment</TH>
                </tr>
              </THead>
              <TBody>
                {rows.map((h, i) => (
                  <TR key={`${h.at ?? ""}-${i}`}>
                    <TD className="text-xs whitespace-nowrap text-slate-600">{formatDateTime(h.at)}</TD>
                    <TD className="text-xs">{h.user_name ?? "–"}</TD>
                    <TD>
                      <Badge tone={h.kind === "approval" ? "accent" : "neutral"}>{humanize(h.kind)}</Badge>
                    </TD>
                    <TD className="text-xs">{humanize(h.action)}</TD>
                    <TD className="font-mono text-xs">{h.field_key ?? "–"}</TD>
                    <TD className="max-w-md text-xs">{h.reason ?? "–"}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )
        }
      </QueryState>
    </Card>
  );
}
