// Side-by-side comparison of every offer's current run: requirement items x vendors.
import { useOffersCompliance } from "@/api/hooks";
import type { Offer, Run } from "@/api/types";
import { Alert, Card, CardHeader, PageLoading, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";

export function VendorComparison({ offers }: { offers: Offer[] }) {
  const withRuns = offers.filter((o) => o.current_run);
  const queries = useOffersCompliance(withRuns.map((o) => o.id));
  if (withRuns.length < 2) return null;

  const runs = queries.map((q) => q.data).filter((r): r is Run => !!r);
  const loading = queries.some((q) => q.isPending);
  const failed = queries.find((q) => q.isError);

  const items = new Map<string, { title: string; order: number }>();
  for (const run of runs) {
    for (const r of run.results) {
      if (!items.has(r.item_key)) items.set(r.item_key, { title: r.title, order: r.order });
    }
  }
  const rows = Array.from(items, ([key, v]) => ({ key, ...v })).sort((a, b) => a.order - b.order);

  return (
    <Card>
      <CardHeader
        title="Vendor comparison"
        description="Current classification of each requirement item per vendor (after engineer overrides). Not a ranking."
      />
      {loading && <PageLoading label="Loading runs…" />}
      {failed && (
        <div className="p-4">
          <Alert tone="bad">Some compliance runs could not be loaded.</Alert>
        </div>
      )}
      {!loading && (
        <Table>
          <THead>
            <tr>
              <TH>Item</TH>
              {runs.map((run) => (
                <TH key={run.id}>
                  {run.vendor_name}
                  <span className="block font-normal normal-case text-muted">{run.analysis_label}</span>
                </TH>
              ))}
            </tr>
          </THead>
          <TBody>
            {rows.map((item) => (
              <TR key={item.key}>
                <TD className="font-medium">{item.title}</TD>
                {runs.map((run) => {
                  const res = run.results.find((r) => r.item_key === item.key);
                  return (
                    <TD key={run.id}>
                      {res ? (
                        <>
                          <StatusBadge kind="classification" value={res.effective_classification} />
                          {res.review_state === "unreviewed" && (
                            <span className="mt-0.5 block text-xxs text-muted">Not yet reviewed</span>
                          )}
                        </>
                      ) : (
                        <span className="text-xs text-muted">Not in this run</span>
                      )}
                    </TD>
                  );
                })}
              </TR>
            ))}
          </TBody>
        </Table>
      )}
    </Card>
  );
}
