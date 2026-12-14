import { useState } from "react";
import { ExternalLink, RefreshCw, ScanLine, Trash2, TriangleAlert } from "lucide-react";
import { apiUrl } from "@/api/client";
import { useReExtract, useRemoveDocument } from "@/api/hooks";
import type { DocumentItem } from "@/api/types";
import { Alert, Badge, Button, ConfirmDialog, StatusBadge, Table, TBody, TD, TH, THead, TR } from "@/components/ui";
import { errorMessage } from "@/api/client";
import { formatBytes, formatDateTime } from "@/lib/format";
import { JobStatus } from "./JobStatus";
import { ROLE_LABELS } from "./UploadForm";

function Warnings({ doc }: { doc: DocumentItem }) {
  if (doc.scanned_pages.length === 0 && doc.warnings.length === 0) return <span className="text-muted">–</span>;
  return (
    <ul className="space-y-1 text-xs">
      {doc.scanned_pages.length > 0 && (
        <li className="flex items-start gap-1 text-warn">
          <ScanLine aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          <span>
            OCR not available in MVP — scanned page{doc.scanned_pages.length > 1 ? "s" : ""}{" "}
            {doc.scanned_pages.join(", ")} not read
          </span>
        </li>
      )}
      {doc.warnings.map((w) => (
        <li key={w} className="flex items-start gap-1 text-warn">
          <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" />
          <span>{w}</span>
        </li>
      ))}
    </ul>
  );
}

/** Document list with status, extraction job, warnings and (optionally) actions. */
export function DocumentTable({
  projectId,
  documents,
  equipmentTags,
  canEdit,
  showActions = true,
}: {
  projectId: string;
  documents: DocumentItem[];
  equipmentTags: Record<string, string>;
  canEdit: boolean;
  showActions?: boolean;
}) {
  const reExtract = useReExtract(projectId);
  const remove = useRemoveDocument(projectId);
  const [removing, setRemoving] = useState<DocumentItem | null>(null);

  return (
    <>
      {reExtract.error && (
        <Alert tone="bad" className="m-3">
          {errorMessage(reExtract.error)}
        </Alert>
      )}
      <Table>
        <THead>
          <tr>
            <TH>Document</TH>
            <TH>Role</TH>
            <TH>Equipment</TH>
            <TH>Status</TH>
            <TH>Extraction job</TH>
            <TH>Warnings</TH>
            <TH>Uploaded</TH>
            {showActions && (
              <TH>
                <span className="sr-only">Actions</span>
              </TH>
            )}
          </tr>
        </THead>
        <TBody>
          {documents.map((doc) => {
            const inactive = doc.status === "deleted" || doc.status === "replaced";
            const jobActive = doc.latest_job?.status === "queued" || doc.latest_job?.status === "running";
            return (
              <TR key={doc.id} className={inactive ? "opacity-60" : undefined}>
                <TD>
                  <span className="font-medium break-all">{doc.filename}</span>
                  <span className="block text-xs text-muted">
                    {doc.file_kind.toUpperCase()} · {formatBytes(doc.size_bytes)}
                    {doc.page_count ? ` · ${doc.page_count} page${doc.page_count > 1 ? "s" : ""}` : ""}
                  </span>
                </TD>
                <TD>
                  <Badge tone="neutral">{ROLE_LABELS[doc.role] ?? doc.role}</Badge>
                </TD>
                <TD>{doc.equipment_id ? (equipmentTags[doc.equipment_id] ?? "–") : "Project-level"}</TD>
                <TD>
                  <StatusBadge kind="document" value={doc.status} />
                </TD>
                <TD>
                  {doc.latest_job ? (
                    <JobStatus job={doc.latest_job} projectId={projectId} equipmentId={doc.equipment_id} />
                  ) : (
                    <span className="text-muted">–</span>
                  )}
                </TD>
                <TD className="max-w-sm min-w-56 text-xs">
                  <Warnings doc={doc} />
                </TD>
                <TD className="text-xs whitespace-nowrap text-slate-600">
                  {formatDateTime(doc.created_at)}
                  {doc.uploaded_by_name && <span className="block">{doc.uploaded_by_name}</span>}
                </TD>
                {showActions && (
                  <TD>
                    <div className="flex justify-end gap-1">
                      <a
                        href={apiUrl(`/documents/${doc.id}/file`)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex h-7 items-center gap-1 rounded-md px-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <ExternalLink aria-hidden className="size-3.5" />
                        View original
                      </a>
                      {canEdit && !inactive && doc.role !== "vendor_offer" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={jobActive || reExtract.isPending}
                          onClick={() => reExtract.mutate(doc.id)}
                        >
                          <RefreshCw aria-hidden className="size-3.5" />
                          Re-extract
                        </Button>
                      )}
                      {canEdit && !inactive && (
                        <Button size="sm" variant="ghost" onClick={() => setRemoving(doc)}>
                          <Trash2 aria-hidden className="size-3.5" />
                          Remove
                        </Button>
                      )}
                    </div>
                  </TD>
                )}
              </TR>
            );
          })}
        </TBody>
      </Table>
      <ConfirmDialog
        open={removing !== null}
        onClose={() => setRemoving(null)}
        title="Remove document"
        description={removing ? `“${removing.filename}” is soft-removed: the original file and its audit history are kept.` : undefined}
        confirmLabel="Remove document"
        tone="danger"
        reasonMinLength={5}
        onConfirm={(reason) => remove.mutateAsync({ did: removing!.id, reason })}
      />
    </>
  );
}
