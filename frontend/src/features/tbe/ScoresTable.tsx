// TBE scores per vendor. While the evaluation is provisional nothing is ranked (P13): rows keep the
// server's alphabetical order and the rank column reads "Not ranked".
import { Badge, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import type { Tbe } from "@/api/types";

export function ScoresTable({ tbe }: { tbe: Tbe }) {
  return (
    <Table>
      <THead>
        <tr>
          <TH>Vendor</TH>
          <TH className="text-right">Technical compliance (TC)</TH>
          <TH className="text-right">Deviation score (DS)</TH>
          <TH className="text-right">Completeness (CO)</TH>
          <TH className="text-right">Total</TH>
          <TH>Rank</TH>
        </tr>
      </THead>
      <TBody>
        {tbe.scores.map((s) => (
          <TR key={s.offer_id}>
            <TD className="font-medium">{s.vendor_name}</TD>
            <TD className="text-right font-mono">{s.technical_compliance ?? "–"}</TD>
            <TD className="text-right font-mono">{s.deviation_score ?? "–"}</TD>
            <TD className="text-right font-mono">{s.completeness ?? "–"}</TD>
            <TD className="text-right font-mono font-semibold">
              {s.evaluable ? (s.total ?? "–") : <span className="font-sans text-xs text-muted">Not evaluable</span>}
              {tbe.provisional && s.evaluable && (
                <span className="block font-sans text-xxs font-normal text-warn">Provisional</span>
              )}
            </TD>
            <TD>
              {tbe.provisional ? (
                <StatusBadge kind="workflow" value="pending" label="Not ranked" />
              ) : s.rank !== null ? (
                <Badge tone="accent">Rank {s.rank}</Badge>
              ) : (
                <span className="text-xs text-muted">–</span>
              )}
            </TD>
          </TR>
        ))}
      </TBody>
    </Table>
  );
}

/** Per-item classification matrix: requirement items x vendors (after engineer overrides). */
export function ItemMatrix({ tbe }: { tbe: Tbe }) {
  const items: { key: string; title: string }[] = [];
  for (const s of tbe.scores) {
    for (const it of s.items) {
      if (!items.some((i) => i.key === it.item_key)) items.push({ key: it.item_key, title: it.title });
    }
  }
  if (items.length === 0) return null;
  return (
    <Table>
      <THead>
        <tr>
          <TH>Item</TH>
          {tbe.scores.map((s) => (
            <TH key={s.offer_id}>{s.vendor_name}</TH>
          ))}
        </tr>
      </THead>
      <TBody>
        {items.map((item) => (
          <TR key={item.key}>
            <TD className="font-medium">{item.title}</TD>
            {tbe.scores.map((s) => {
              const it = s.items.find((i) => i.item_key === item.key);
              return (
                <TD key={s.offer_id}>
                  {it ? (
                    <div className="flex flex-wrap gap-1">
                      <StatusBadge kind="classification" value={it.classification} />
                      {it.severity && <StatusBadge kind="severity" value={it.severity} />}
                    </div>
                  ) : (
                    <span className="text-xs text-muted">–</span>
                  )}
                </TD>
              );
            })}
          </TR>
        ))}
      </TBody>
    </Table>
  );
}
