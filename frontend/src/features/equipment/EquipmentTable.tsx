import { Link } from "react-router";
import type { EquipmentSummary } from "@/api/types";
import { useSelection } from "@/app/context";
import { Badge, Button, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";

/** Equipment rows with MDS / offer / TBE state. The "Select" button sets the top-bar selection. */
export function EquipmentTable({ items }: { items: EquipmentSummary[] }) {
  const { equipmentId, selectEquipment } = useSelection();
  return (
    <Table>
      <THead>
        <tr>
          <TH>Tag</TH>
          <TH>Service</TH>
          <TH>MDS</TH>
          <TH className="text-right">Documents</TH>
          <TH className="text-right">Vendor offers</TH>
          <TH>TBE</TH>
          <TH>
            <span className="sr-only">Actions</span>
          </TH>
        </tr>
      </THead>
      <TBody>
        {items.map((eq) => {
          const selected = eq.id === equipmentId;
          return (
            <TR key={eq.id} className={selected ? "bg-accent-soft/50" : undefined}>
              <TD className="font-medium">
                <Link
                  to={`/equipment/${eq.id}?project=${encodeURIComponent(eq.project_id)}&equipment=${encodeURIComponent(eq.id)}`}
                  className="text-accent hover:underline"
                >
                  {eq.tag}
                </Link>
              </TD>
              <TD>{eq.service ?? "–"}</TD>
              <TD>
                {eq.mds_state ? (
                  <StatusBadge kind="revision" value={eq.mds_state} label={eq.mds_label ?? undefined} />
                ) : (
                  <span className="text-xs text-muted">No MDS yet</span>
                )}
              </TD>
              <TD className="text-right tabular-nums">{eq.document_count}</TD>
              <TD className="text-right tabular-nums">{eq.offer_count}</TD>
              <TD>
                {eq.tbe_state ? (
                  <StatusBadge kind="tbe" value={eq.tbe_state} />
                ) : (
                  <span className="text-xs text-muted">No TBE yet</span>
                )}
              </TD>
              <TD className="text-right">
                {selected ? (
                  <Badge tone="accent">Selected</Badge>
                ) : (
                  <Button size="sm" variant="secondary" onClick={() => selectEquipment(eq.id)}>
                    Select
                  </Button>
                )}
              </TD>
            </TR>
          );
        })}
      </TBody>
    </Table>
  );
}
