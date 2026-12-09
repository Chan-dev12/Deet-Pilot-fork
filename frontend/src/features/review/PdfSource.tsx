// PDF source view: the original file in the browser's PDF viewer at the source page, plus the
// recorded locator (page, location label, bounding box) and the verbatim quote (P1).
import { ExternalLink } from "lucide-react";
import { apiUrl } from "@/api/client";
import type { SourceRef } from "@/api/types";
import { sourceLabel } from "./lib";

export function PdfSource({
  documentId,
  documentName,
  source,
}: {
  documentId: string;
  documentName: string;
  /** The selected field's source when it is in this document. */
  source: SourceRef | null;
}) {
  const page = source?.page ?? 1;
  const fileUrl = apiUrl(`/documents/${documentId}/file`);
  const src = `${fileUrl}#page=${page}`;
  return (
    <div className="space-y-2">
      {source ? (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 px-3 pt-3 text-xs">
          <dt className="text-muted">Page</dt>
          <dd className="font-mono">{source.page ?? "–"}</dd>
          <dt className="text-muted">Location</dt>
          <dd className="font-mono">{sourceLabel(source)}</dd>
          <dt className="text-muted">Bounding box</dt>
          <dd className="font-mono">
            {source.bbox ? `${source.bbox.join(", ")} (pt: x0, top, x1, bottom)` : "Not recorded"}
          </dd>
          <dt className="text-muted">Quote</dt>
          <dd>
            {source.quote ? (
              <blockquote className="rounded border-l-2 border-amber-500 bg-amber-50 px-2 py-1 font-mono text-xxs whitespace-pre-wrap text-slate-800">
                {source.quote}
              </blockquote>
            ) : (
              "–"
            )}
          </dd>
        </dl>
      ) : (
        <p className="px-3 pt-3 text-xs text-muted">
          The selected field has no source in this document. Showing page 1.
        </p>
      )}
      <div className="flex justify-end px-3">
        <a
          href={src}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
        >
          <ExternalLink aria-hidden className="size-3.5" />
          Open PDF in a new tab
        </a>
      </div>
      {/* key forces a reload when the page changes (most viewers ignore a hash-only change). */}
      <iframe
        key={src}
        src={src}
        title={`${documentName}, page ${page}`}
        className="h-[60vh] w-full border-t border-line bg-slate-100"
      />
    </div>
  );
}
