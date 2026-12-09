// Upload a vendor offer (.xlsx / .pdf). Offers are pinned to the latest approved MDS revision, so
// the form is disabled with an explanation until one exists (P6).
import { useRef, useState, type FormEvent } from "react";
import { Upload } from "lucide-react";
import { useMds, useUploadOffer } from "@/api/hooks";
import { usePermissions } from "@/app/auth";
import { DisabledReason, ProblemAlert } from "@/components/common";
import { Button, Card, CardBody, CardHeader, FormField, Input } from "@/components/ui";

export function UploadOfferForm({ equipmentId, onUploaded }: { equipmentId: string; onUploaded: (offerId: string) => void }) {
  const { canEdit } = usePermissions();
  const mds = useMds(equipmentId);
  const upload = useUploadOffer(equipmentId);
  const [vendor, setVendor] = useState("");
  const [reference, setReference] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const approved = mds.data?.revisions.find((r) => r.state === "approved") ?? null;
  const disabled = !canEdit || !approved;
  const ok = vendor.trim().length > 0 && !!file;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!ok || !file) return;
    upload.mutate(
      { file, vendor_name: vendor.trim(), reference: reference.trim() || undefined },
      {
        onSuccess: (offer) => {
          setVendor("");
          setReference("");
          setFile(null);
          if (fileRef.current) fileRef.current.value = "";
          onUploaded(offer.id);
        },
      },
    );
  }

  return (
    <Card>
      <CardHeader
        title="Add vendor offer"
        description={
          approved
            ? `New offers are checked against ${approved.label}.`
            : "Offers are checked against an engineer-approved MDS revision."
        }
      />
      <CardBody>
        <form onSubmit={submit} className="grid grid-cols-[1fr_1fr_1.4fr_auto] items-end gap-3">
          <FormField label="Vendor name" required>
            {(props) => (
              <Input {...props} value={vendor} disabled={disabled} onChange={(e) => setVendor(e.target.value)} />
            )}
          </FormField>
          <FormField label="Offer reference">
            {(props) => (
              <Input
                {...props}
                value={reference}
                disabled={disabled}
                onChange={(e) => setReference(e.target.value)}
              />
            )}
          </FormField>
          <FormField label="Offer file (.xlsx or .pdf)" required>
            {(props) => (
              <Input
                {...props}
                ref={fileRef}
                type="file"
                accept=".xlsx,.pdf,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                disabled={disabled}
                className="py-1.5 text-xs"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            )}
          </FormField>
          <Button type="submit" disabled={disabled || !ok} loading={upload.isPending}>
            <Upload aria-hidden className="size-4" />
            Upload offer
          </Button>
        </form>
        <div className="mt-2 space-y-1">
          {!canEdit && <DisabledReason>Engineer role required to add offers.</DisabledReason>}
          {canEdit && mds.data && !approved && (
            <DisabledReason>
              No approved MDS revision for this equipment yet. Approve a revision in Engineer Review first.
            </DisabledReason>
          )}
          {upload.error && <ProblemAlert error={upload.error} title="Offer not uploaded" />}
        </div>
      </CardBody>
    </Card>
  );
}
