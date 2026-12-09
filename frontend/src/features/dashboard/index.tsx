import type { ReactNode } from "react";
import { ArrowRight, ClipboardCheck } from "lucide-react";
import { Link } from "react-router";
import { useDashboard } from "@/api/hooks";
import type { Dashboard } from "@/api/types";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import {
  Card,
  CardHeader,
  EmptyState,
  StatusBadge,
  Table,
  TBody,
  TD,
  TH,
  THead,
  TR,
} from "@/components/ui";
import { AuditTable } from "@/features/audit/AuditTable";

type PendingApproval = Dashboard["pending_approvals"][number];

/** MDS approvals open Engineer Review on that revision; TBE approvals open the equipment page. */
function approvalHref(p: PendingApproval): string {
  if (p.kind === "tbe" && p.equipment_id) return `/equipment/${encodeURIComponent(p.equipment_id)}`;
  return `/review?revision=${encodeURIComponent(p.revision_id)}`;
}

function Stat({ label, value, hint }: { label: string; value: number; hint?: ReactNode }) {
  return (
    <Card className="px-4 py-3">
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-ink tabular-nums">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted">{hint}</p>}
    </Card>
  );
}

export function DashboardPage() {
  const query = useDashboard();
  return (
    <>
      <PageHeader
        title="Dashboard"
        breadcrumb={false}
        description="Live counts across all projects. Every number comes from the database."
      />
      <QueryState query={query} loadingLabel="Loading dashboard…">
        {(d) => (
          <div className="space-y-5">
            <div className="grid grid-cols-5 gap-3">
              <Stat label="Active projects" value={d.active_projects} />
              <Stat label="Equipment items" value={d.equipment_count} />
              <Stat label="Documents processed" value={d.documents_processed} />
              <Stat label="Pending approvals" value={d.pending_approvals.length} hint="Waiting for an approver" />
              <Stat label="Open deviations" value={d.open_deviations} />
            </div>

            <div className="grid grid-cols-5 gap-5">
              <Card className="col-span-2">
                <CardHeader title="Pending approvals" description="Submitted MDS revisions and TBEs waiting for an approver." />
                {d.pending_approvals.length === 0 ? (
                  <EmptyState icon={ClipboardCheck} title="Nothing waiting for approval">
                    Engineers submit an MDS draft for approval in Engineer Review.
                  </EmptyState>
                ) : (
                  <ul className="divide-y divide-slate-100">
                    {d.pending_approvals.map((p) => (
                      <li key={p.revision_id}>
                        <Link
                          to={approvalHref(p)}
                          className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-slate-50"
                        >
                          <span>
                            <span className="font-medium text-ink">{p.equipment_tag}</span>
                            <span className="text-muted"> · {p.project_code}</span>
                            <span className="block text-xs text-muted">
                              {p.kind === "tbe" ? "Technical bid evaluation" : p.label}
                            </span>
                          </span>
                          <span className="flex items-center gap-1 text-xs font-medium text-accent">
                            Review <ArrowRight aria-hidden className="size-3.5" />
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <Card className="col-span-3">
                <CardHeader
                  title="Vendor compliance summary"
                  description="Requirement items per vendor offer, from each offer's current compliance run."
                />
                {d.compliance_summary.length === 0 ? (
                  <EmptyState title="No compliance runs yet">
                    Upload a vendor offer in Vendor Compliance once an MDS revision is approved.
                  </EmptyState>
                ) : (
                  <Table>
                    <THead>
                      <tr>
                        <TH>Equipment</TH>
                        <TH>Vendor</TH>
                        <TH className="text-right">
                          <StatusBadge kind="classification" value="compliant" />
                        </TH>
                        <TH className="text-right">
                          <StatusBadge kind="classification" value="deviating" />
                        </TH>
                        <TH className="text-right">
                          <StatusBadge kind="classification" value="unclear" />
                        </TH>
                        <TH className="text-right">
                          <StatusBadge kind="classification" value="missing" />
                        </TH>
                      </tr>
                    </THead>
                    <TBody>
                      {d.compliance_summary.map((row) => (
                        <TR key={`${row.equipment_tag}-${row.vendor}`}>
                          <TD className="font-medium">{row.equipment_tag}</TD>
                          <TD>{row.vendor}</TD>
                          <TD className="text-right tabular-nums">{row.compliant}</TD>
                          <TD className="text-right tabular-nums">{row.deviating}</TD>
                          <TD className="text-right tabular-nums">{row.unclear}</TD>
                          <TD className="text-right tabular-nums">{row.missing}</TD>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                )}
              </Card>
            </div>

            <Card>
              <CardHeader
                title="Recent activity"
                description="Last 10 audit entries."
                actions={
                  <Link to="/audit" className="text-xs font-medium text-accent hover:underline">
                    Full audit history
                  </Link>
                }
              />
              {d.recent_activity.length === 0 ? (
                <EmptyState title="No activity recorded yet">
                  Actions such as uploads, corrections and approvals appear here.
                </EmptyState>
              ) : (
                <AuditTable entries={d.recent_activity} />
              )}
            </Card>
          </div>
        )}
      </QueryState>
    </>
  );
}
