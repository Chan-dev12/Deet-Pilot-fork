// "Choose source": pick which extracted value of this field the MDS uses. Every candidate is shown
// with its own source (P4: no silent conflict resolution); the engineer must give a reason.
import { useEffect, useId, useState, type FormEvent } from "react";
import { errorMessage } from "@/api/client";
import { useExtractedFields } from "@/api/hooks";
import type { MdsField } from "@/api/types";
import { QueryState } from "@/components/QueryState";
import { Alert, Button, Dialog, FormField, Textarea } from "@/components/ui";
import { cn } from "@/lib/cn";
import { valueWithUnit } from "@/lib/format";
import { sourceLabel } from "./lib";

const MIN_REASON = 5;

export function ChooseSourceDialog({
  equipmentId,
  field,
  open,
  onClose,
  onSubmit,
}: {
  equipmentId: string;
  field: MdsField;
  open: boolean;
  onClose: () => void;
  onSubmit: (body: { extracted_field_id: string; reason: string }) => Promise<unknown>;
}) {
  const formId = useId();
  const extracted = useExtractedFields(open ? equipmentId : null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setChosen(field.source_extracted_field_id);
    setReason("");
    setError(null);
    setBusy(false);
  }, [open, field.field_key]); // reset only when (re)opened, not on background refetch

  const ok = !!chosen && reason.trim().length >= MIN_REASON;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ok || !chosen) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ extracted_field_id: chosen, reason: reason.trim() });
      onClose();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="lg"
      title={`Choose source for ${field.display_name}`}
      description="All extracted values of this field. The value you choose is used in the MDS; the others are kept."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} loading={busy} disabled={!ok}>
            Use this source
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} className="space-y-3">
        <QueryState query={extracted} loadingLabel="Loading extracted values…">
          {(all) => {
            const candidates = all.filter((c) => c.field_key === field.field_key && c.status !== "superseded");
            if (candidates.length === 0) {
              return <Alert tone="warn">No extracted values exist for this field.</Alert>;
            }
            return (
              <fieldset className="space-y-2">
                <legend className="sr-only">Extracted values</legend>
                {candidates.map((c) => (
                  <label
                    key={c.id}
                    className={cn(
                      "flex cursor-pointer gap-3 rounded-md border p-2.5 text-xs",
                      chosen === c.id ? "border-accent bg-accent-soft" : "border-line hover:bg-slate-50",
                    )}
                  >
                    <input
                      type="radio"
                      name="candidate"
                      className="mt-0.5"
                      checked={chosen === c.id}
                      onChange={() => setChosen(c.id)}
                    />
                    <span className="min-w-0 flex-1 space-y-0.5">
                      <span className="block font-mono text-sm text-ink">
                        {c.text_value ?? valueWithUnit(c.original_value, c.original_unit)}
                        {c.normalised_value && (
                          <span className="ml-2 text-xs text-muted">
                            → {valueWithUnit(c.normalised_value, c.normalised_unit)}
                          </span>
                        )}
                        {c.id === field.source_extracted_field_id && (
                          <span className="ml-2 font-sans text-xxs font-semibold text-accent">(currently used)</span>
                        )}
                      </span>
                      <span className="block text-slate-700">
                        {c.source?.document_name ?? "No source"} · {sourceLabel(c.source)}
                      </span>
                      {c.source?.quote && (
                        <q className="block font-mono text-xxs text-slate-600">{c.source.quote}</q>
                      )}
                      <span className="block text-muted">
                        {c.extraction_method_label} · confidence {c.confidence ?? "–"}
                        {c.normalisation_note ? ` · ${c.normalisation_note}` : ""}
                      </span>
                    </span>
                  </label>
                ))}
              </fieldset>
            );
          }}
        </QueryState>
        <FormField label="Reason" required hint={`At least ${MIN_REASON} characters. Recorded in the audit history.`}>
          {(props) => (
            <Textarea {...props} value={reason} onChange={(e) => setReason(e.target.value)} required />
          )}
        </FormField>
        {error && <Alert tone="bad">{error}</Alert>}
      </form>
    </Dialog>
  );
}
