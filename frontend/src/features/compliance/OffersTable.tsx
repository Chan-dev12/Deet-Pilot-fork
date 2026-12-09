// Vendor offers for the equipment: pinned MDS revision, document, current run counts and actions.
import { ExternalLink } from "lucide-react";
import { apiUrl } from "@/api/client";
import type { Offer } from "@/api/types";
import { Button, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format";
import { RunComplianceButton } from "./RunComplianceButton";

const CLASSES = ["compliant", "deviating", "unclear", "missing"] as const;

export function OffersTable({
  equipmentId,
  offers,
  selectedId,
  onSelect,
}: {
  equipmentId: string;
  offers: Offer[];
  selectedId: string | null;
  onSelect: (offerId: string) => void;
}) {
  return (
    <Table>
      <THead>
        <tr>
          <TH>Vendor</TH>
          <TH>Reference</TH>
          <TH>MDS revision</TH>
          <TH>Document</TH>
          <TH>Current run</TH>
          {CLASSES.map((c) => (
            <TH key={c} className="text-right">
              <StatusBadge kind="classification" value={c} />
            </TH>
          ))}
          <TH>Actions</TH>
        </tr>
      </THead>
      <TBody>
        {offers.map((o) => {
          const selected = o.id === selectedId;
          return (
            <TR key={o.id} className={cn(selected && "bg-accent-soft/60")}>
              <TD className="font-medium">{o.vendor_name}</TD>
              <TD>{o.reference ?? "–"}</TD>
              <TD className="text-xs">{o.mds_revision_label}</TD>
              <TD className="text-xs">
                {o.document ? (
                  <a
                    href={apiUrl(`/documents/${o.document.id}/file`)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-accent hover:underline"
                  >
                    {o.document.filename}
                    <ExternalLink aria-hidden className="size-3" />
                  </a>
                ) : (
                  "No document"
                )}
              </TD>
              <TD className="text-xs">
                {o.current_run ? (
                  <>
                    <span className="block">{o.current_run.analysis_label}</span>
                    <span className="text-muted">{formatDateTime(o.current_run.created_at)}</span>
                  </>
                ) : (
                  <span className="text-muted">Not run yet</span>
                )}
              </TD>
              {CLASSES.map((c) => (
                <TD key={c} className="text-right tabular-nums">
                  {o.current_run ? o.current_run.counts[c] : "–"}
                </TD>
              ))}
              <TD>
                <div className="flex flex-wrap items-start gap-1.5">
                  <Button
                    size="sm"
                    variant={selected ? "primary" : "secondary"}
                    aria-pressed={selected}
                    disabled={!o.current_run}
                    title={o.current_run ? undefined : "Run compliance first"}
                    onClick={() => onSelect(o.id)}
                  >
                    {selected ? "Showing matrix" : "Show matrix"}
                  </Button>
                  <RunComplianceButton equipmentId={equipmentId} offerId={o.id} hasRun={!!o.current_run} />
                </div>
              </TD>
            </TR>
          );
        })}
      </TBody>
    </Table>
  );
}
