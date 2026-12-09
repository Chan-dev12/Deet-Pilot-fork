// Compliance matrix of one offer's current run, with the analysis mode label shown verbatim and
// the list of fields that have no approved check (never silently treated as compliant).
import { Bot } from "lucide-react";
import { useOfferCompliance } from "@/api/hooks";
import type { Run } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { ExportButton } from "@/components/common";
import { QueryState } from "@/components/QueryState";
import { Badge, Card, CardHeader, EmptyState, Table, TBody, TH, THead } from "@/components/ui";
import { formatDateTime } from "@/lib/format";
import { MatrixRow } from "./MatrixRow";

function Matrix({ run, equipmentId }: { run: Run; equipmentId: string }) {
  const { canEdit } = usePermissions();
  const reviewable = canEdit && run.is_current !== false;
  const reviewed = run.results.filter((r) => r.review_state !== "unreviewed").length;
  return (
    <Card>
      <CardHeader
        title={`Compliance matrix · ${run.vendor_name}`}
        description={`Against ${run.mds_revision_label} · run ${formatDateTime(run.created_at)} · ${reviewed} of ${run.results.length} results reviewed by an engineer`}
        actions={
          <>
            <Badge tone={run.llm_mode === "ai" ? "accent" : "neutral"}>
              <Bot aria-hidden className="size-3.5" />
              {run.analysis_label}
            </Badge>
            <ExportButton
              path={`/compliance-runs/${run.id}/export`}
              fallbackName={`Compliance_${run.vendor_name.replace(/[^A-Za-z0-9]+/g, "_")}.xlsx`}
              label="Export matrix (Excel)"
            />
          </>
        }
      />
      {run.results.length === 0 ? (
        <EmptyState title="No requirement items were checked" />
      ) : (
        <Table>
          <THead>
            <tr>
              <TH>Item</TH>
              <TH>Required</TH>
              <TH>Offered</TH>
              <TH>Result</TH>
              <TH>Explanation / rule</TH>
              <TH>Evidence</TH>
              <TH>Clarification</TH>
              <TH>Review</TH>
            </tr>
          </THead>
          <TBody>
            {run.results.map((r) => (
              <MatrixRow key={r.id} result={r} equipmentId={equipmentId} reviewable={reviewable} />
            ))}
          </TBody>
        </Table>
      )}
      {run.not_checked.length > 0 && (
        <details className="border-t border-line px-4 py-3 text-sm">
          <summary className="cursor-pointer font-medium text-slate-800">
            Not checked: no approved check configured ({run.not_checked.length} MDS field
            {run.not_checked.length === 1 ? "" : "s"})
          </summary>
          <ul className="mt-2 columns-3 gap-6 text-xs text-slate-700">
            {run.not_checked.map((f) => (
              <li key={f.field_key}>{f.display_name}</li>
            ))}
          </ul>
        </details>
      )}
    </Card>
  );
}

export function ComplianceMatrix({ offerId, equipmentId }: { offerId: string; equipmentId: string }) {
  const query = useOfferCompliance(offerId);
  return (
    <QueryState query={query} loadingLabel="Loading compliance matrix…">
      {(run) =>
        run ? (
          <Matrix run={run} equipmentId={equipmentId} />
        ) : (
          <Card>
            <EmptyState title="No compliance run for this offer">Use “Run compliance” in the offers table.</EmptyState>
          </Card>
        )
      }
    </QueryState>
  );
}
