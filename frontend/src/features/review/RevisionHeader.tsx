// Revision header: label, state, template label, counts summary, revision switcher and exports.
import { useMds } from "@/api/hooks";
import type { Revision } from "@/api/types";
import { ExportButton } from "@/components/common";
import { Alert, Card, CardBody, CardHeader, FormField, Select, StatusBadge } from "@/components/ui";

const COUNTS: { key: keyof Revision["counts"]; label: string }[] = [
  { key: "populated", label: "Populated" },
  { key: "missing", label: "Missing" },
  { key: "not_applicable", label: "N/A" },
  { key: "conflict", label: "Conflicts" },
  { key: "attention", label: "Need attention" },
];

export function RevisionHeader({
  revision,
  equipmentId,
  onSwitch,
}: {
  revision: Revision;
  equipmentId: string;
  onSwitch: (revisionId: string) => void;
}) {
  const mds = useMds(equipmentId);
  const fileBase = `MDS_${revision.label.replace(/[^A-Za-z0-9]+/g, "_")}`;
  return (
    <Card>
      <CardHeader
        title={
          <span className="flex items-center gap-2">
            {revision.label}
            <StatusBadge kind="revision" value={revision.state} />
          </span>
        }
        description={revision.schema_label ? `Field schema: ${revision.schema_label}` : undefined}
        actions={
          <>
            <ExportButton
              path={`/mds-revisions/${revision.id}/export`}
              query={{ format: "xlsx" }}
              fallbackName={`${fileBase}.xlsx`}
              label="Excel"
            />
            <ExportButton
              path={`/mds-revisions/${revision.id}/export`}
              query={{ format: "pdf" }}
              fallbackName={`${fileBase}.pdf`}
              label="PDF"
            />
          </>
        }
      />
      <CardBody className="space-y-3">
        <Alert tone="warn" title={revision.template_label}>
          {revision.issued_at
            ? "This approved revision was issued for enquiry and exports without the draft watermark."
            : "Exports of this revision carry the watermark “DRAFT – NOT FOR VENDOR RELEASE” until it is approved and issued for enquiry."}
        </Alert>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <dl className="flex flex-wrap gap-2" aria-label="Field counts">
            {COUNTS.map((c) => (
              <div key={c.key} className="min-w-24 rounded-md border border-line px-3 py-1.5">
                <dt className="text-xxs text-muted uppercase">{c.label}</dt>
                <dd className="text-lg font-semibold tabular-nums text-ink">{revision.counts[c.key]}</dd>
              </div>
            ))}
          </dl>
          {mds.data && mds.data.revisions.length > 1 && (
            <FormField label="Revision" className="w-64">
              {(props) => (
                <Select {...props} value={revision.id} onChange={(e) => onSwitch(e.target.value)}>
                  {mds.data.revisions.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.label} ({r.state.replace("_", " ")})
                    </option>
                  ))}
                </Select>
              )}
            </FormField>
          )}
        </div>
      </CardBody>
    </Card>
  );
}
