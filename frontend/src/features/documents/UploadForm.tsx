import { useRef, useState, type FormEvent } from "react";
import { Upload } from "lucide-react";
import { errorMessage } from "@/api/client";
import { useUploadDocument } from "@/api/hooks";
import type { DocumentRole, EquipmentSummary } from "@/api/types";
import { Alert, Button, FormField, Input, Select } from "@/components/ui";

/** Roles that can be uploaded here; vendor offers are uploaded in Vendor Compliance. */
export const UPLOAD_ROLES: { value: Exclude<DocumentRole, "vendor_offer">; label: string }[] = [
  { value: "pds", label: "Process Data Sheet (PDS)" },
  { value: "project_spec", label: "Project specification" },
  { value: "material_spec", label: "Material specification" },
  { value: "other", label: "Other" },
];

export const ROLE_LABELS: Record<DocumentRole, string> = {
  pds: "PDS",
  project_spec: "Project spec",
  material_spec: "Material spec",
  vendor_offer: "Vendor offer",
  other: "Other",
};

const ACCEPTED = [".xlsx", ".pdf"];

function fileProblem(file: File | null): string | null {
  if (!file) return null;
  const name = file.name.toLowerCase();
  if (name.endsWith(".xls")) return "Legacy .xls files are not supported in the MVP. Save the workbook as .xlsx.";
  if (name.endsWith(".xlsm")) return "Macro-enabled workbooks are refused. Save the workbook as .xlsx.";
  if (!ACCEPTED.some((ext) => name.endsWith(ext))) return "Only .xlsx and .pdf files can be uploaded.";
  if (file.size > 50 * 1024 * 1024) return "The file is larger than the 50 MB limit.";
  return null;
}

export function UploadForm({
  projectId,
  equipment,
  defaultEquipmentId,
}: {
  projectId: string;
  equipment: EquipmentSummary[];
  defaultEquipmentId: string | null;
}) {
  const upload = useUploadDocument(projectId);
  const [role, setRole] = useState<Exclude<DocumentRole, "vendor_offer">>("pds");
  const [equipmentId, setEquipmentId] = useState<string>(defaultEquipmentId ?? "");
  const [file, setFile] = useState<File | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const problem = fileProblem(file);
  const needsEquipment = role === "pds" && !equipmentId;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || problem || needsEquipment) return;
    upload.mutate(
      { file, role, equipment_id: equipmentId || null },
      {
        onSuccess: () => {
          setFile(null);
          if (fileRef.current) fileRef.current.value = "";
        },
      },
    );
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <FormField label="Document role" required>
          {(props) => (
            <Select
              {...props}
              value={role}
              onChange={(e) => setRole(e.target.value as typeof role)}
            >
              {UPLOAD_ROLES.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </Select>
          )}
        </FormField>
        <FormField
          label="Equipment"
          required={role === "pds"}
          error={needsEquipment ? "A PDS must be attached to an equipment item." : undefined}
        >
          {(props) => (
            <Select {...props} value={equipmentId} onChange={(e) => setEquipmentId(e.target.value)}>
              <option value="">None (project-level document)</option>
              {equipment.map((eq) => (
                <option key={eq.id} value={eq.id}>
                  {eq.tag}
                </option>
              ))}
            </Select>
          )}
        </FormField>
      </div>
      <FormField
        label="File"
        required
        hint="Excel workbook (.xlsx) or PDF, up to 50 MB. Scanned pages are detected and flagged: OCR is not available in the MVP."
        error={problem ?? undefined}
      >
        {(props) => (
          <Input
            {...props}
            ref={fileRef}
            type="file"
            accept=".xlsx,.pdf,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            className="h-auto py-1.5 file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-2 file:py-1 file:text-sm"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        )}
      </FormField>
      <p className="text-xs text-muted">Vendor offers are uploaded in Vendor Compliance.</p>
      {upload.error && <Alert tone="bad">{errorMessage(upload.error)}</Alert>}
      <div className="flex justify-end">
        <Button type="submit" loading={upload.isPending} disabled={!file || !!problem || needsEquipment}>
          <Upload aria-hidden className="size-4" />
          Upload and extract
        </Button>
      </div>
    </form>
  );
}
