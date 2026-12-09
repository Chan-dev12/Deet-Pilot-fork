import type { SourceRef } from "@/api/types";

/** "Sheet1!B12" / "Page 2 · table row 4" style label for a source reference. */
export function sourceLocationLabel(source: SourceRef | null, fallback?: string | null): string {
  if (fallback) return fallback;
  if (!source) return "–";
  if (source.kind === "excel_cell") return `${source.sheet ?? "Sheet"}!${source.cell ?? "?"}`;
  const parts = [`Page ${source.page ?? "?"}`];
  if (source.kind === "pdf_table_cell" && source.row_index !== null) parts.push(`table row ${source.row_index + 1}`);
  if (source.kind === "pdf_text_line" && source.line_index !== null) parts.push(`line ${source.line_index + 1}`);
  return parts.join(" · ");
}

/** Document + location, with the verbatim quote available on hover and on expand (P1). */
export function SourceCell({ source, location }: { source: SourceRef | null; location?: string | null }) {
  if (!source) return <span className="text-xs text-muted">No source</span>;
  const label = sourceLocationLabel(source, location);
  return (
    <div className="max-w-64 text-xs">
      <p className="truncate font-medium text-slate-800" title={source.document_name}>
        {source.document_name}
      </p>
      {source.quote ? (
        <details className="group">
          <summary className="cursor-pointer text-slate-600 hover:text-accent" title={source.quote}>
            {label}
          </summary>
          <blockquote className="mt-1 rounded border-l-2 border-slate-300 bg-slate-50 px-2 py-1 font-mono text-xxs whitespace-pre-wrap text-slate-700">
            {source.quote}
          </blockquote>
          {source.bbox && (
            <p className="mt-0.5 text-xxs text-muted">Bounding box: {source.bbox.join(", ")}</p>
          )}
        </details>
      ) : (
        <p className="text-slate-600">{label}</p>
      )}
    </div>
  );
}
