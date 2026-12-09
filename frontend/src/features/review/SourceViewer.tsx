// Left half of the review split view: the selected field's source in its original document.
import { useEffect, useState } from "react";
import { FileSearch } from "lucide-react";
import { useParsedContent } from "@/api/hooks";
import type { MdsField } from "@/api/types";
import { QueryState } from "@/components/QueryState";
import { Card, CardHeader, EmptyState, FormField, Select } from "@/components/ui";
import { PdfSource } from "./PdfSource";
import { SheetGrid } from "./SheetGrid";
import { sourceLabel } from "./lib";

export function SourceViewer({
  field,
  documents,
}: {
  field: MdsField | null;
  documents: { id: string; name: string }[];
}) {
  const fieldDoc = field?.source?.document_id ?? null;
  const [docId, setDocId] = useState<string | null>(fieldDoc ?? documents[0]?.id ?? null);

  // Selecting a field jumps to its source document.
  useEffect(() => {
    if (fieldDoc) setDocId(fieldDoc);
  }, [fieldDoc, field?.field_key]);

  const content = useParsedContent(docId);
  const docName = documents.find((d) => d.id === docId)?.name ?? "Document";
  const source = field?.source && field.source.document_id === docId ? field.source : null;

  return (
    <Card className="overflow-hidden">
      <CardHeader
        title="Source document"
        description={
          field
            ? field.source
              ? `${field.display_name}: ${field.source.document_name} · ${sourceLabel(field.source)}`
              : `${field.display_name}: no source reference (${field.extraction_method_label ?? "no value"})`
            : "Select a field on the right to see where its value came from."
        }
      />
      {documents.length > 1 && (
        <div className="border-b border-line px-3 py-2">
          <FormField label="Document">
            {(props) => (
              <Select {...props} value={docId ?? ""} onChange={(e) => setDocId(e.target.value || null)}>
                {documents.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </Select>
            )}
          </FormField>
        </div>
      )}
      {source?.quote && source.kind === "excel_cell" && (
        <div className="border-b border-line px-3 py-2 text-xs">
          <span className="text-muted">Quote: </span>
          <q className="font-mono">{source.quote}</q>
        </div>
      )}
      {!docId ? (
        <EmptyState icon={FileSearch} title="No source documents">
          None of this revision's values carries a document source (manual entries or missing values).
        </EmptyState>
      ) : (
        <QueryState query={content} loadingLabel="Loading document…">
          {(data) =>
            data.file_kind === "xlsx" ? (
              <SheetGrid content={data} sheet={source?.sheet ?? null} cell={source?.cell ?? null} />
            ) : (
              <PdfSource documentId={docId} documentName={docName} source={source} />
            )
          }
        </QueryState>
      )}
    </Card>
  );
}
