import { useEffect, useState, type FormEvent } from "react";
import { errorMessage } from "@/api/client";
import { useResolveConflict } from "@/api/hooks";
import type { Conflict } from "@/api/types";
import { Alert, Button, Dialog, FormField, Textarea } from "@/components/ui";
import { valueWithUnit } from "@/lib/format";
import { sourceLocationLabel } from "./SourceCell";

const MIN_REASON = 5;

export function ResolveConflictDialog({
  equipmentId,
  conflict,
  onClose,
}: {
  equipmentId: string;
  conflict: Conflict | null;
  onClose: () => void;
}) {
  const resolve = useResolveConflict(equipmentId);
  const [chosen, setChosen] = useState<string>("");
  const [reason, setReason] = useState("");

  useEffect(() => {
    setChosen("");
    setReason("");
    resolve.reset();
  }, [conflict?.id]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!conflict || !chosen || reason.trim().length < MIN_REASON) return;
    resolve.mutate(
      { cid: conflict.id, chosen_extracted_field_id: chosen, reason: reason.trim() },
      { onSuccess: onClose },
    );
  }

  const formId = "resolve-conflict-form";
  return (
    <Dialog
      open={conflict !== null}
      onClose={onClose}
      title={conflict ? `Resolve conflict: ${conflict.display_name}` : "Resolve conflict"}
      description="Choose the value the MDS should use. All candidates and sources are kept."
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form={formId}
            loading={resolve.isPending}
            disabled={!chosen || reason.trim().length < MIN_REASON}
          >
            Resolve conflict
          </Button>
        </>
      }
    >
      {conflict && (
        <form id={formId} onSubmit={submit} className="space-y-4">
          <fieldset className="space-y-2">
            <legend className="mb-1 text-xs font-medium text-slate-700">Candidate values</legend>
            {conflict.candidates.map((cand) => (
              <label
                key={cand.id}
                className="flex cursor-pointer items-start gap-2.5 rounded border border-slate-200 p-2.5 has-[:checked]:border-blue-500 has-[:checked]:bg-accent-soft"
              >
                <input
                  type="radio"
                  name="candidate"
                  value={cand.id}
                  checked={chosen === cand.id}
                  onChange={() => setChosen(cand.id)}
                  className="mt-1"
                />
                <span className="text-sm">
                  <span className="font-mono">{valueWithUnit(cand.original_value, cand.original_unit)}</span>
                  {cand.normalised_value && (
                    <span className="text-muted">
                      {" "}
                      → {valueWithUnit(cand.normalised_value, cand.normalised_unit)}
                    </span>
                  )}
                  <span className="block text-xs text-muted">
                    {cand.source?.document_name ?? "No source"} ·{" "}
                    {sourceLocationLabel(cand.source, cand.source_location)} · {cand.extraction_method_label}
                    {cand.confidence ? ` · confidence ${cand.confidence}` : ""}
                  </span>
                  {cand.source?.quote && (
                    <span className="mt-1 block font-mono text-xxs text-slate-600">“{cand.source.quote}”</span>
                  )}
                </span>
              </label>
            ))}
          </fieldset>
          <FormField label="Reason" required hint={`At least ${MIN_REASON} characters. Recorded in the audit history.`}>
            {(props) => (
              <Textarea {...props} value={reason} onChange={(e) => setReason(e.target.value)} required />
            )}
          </FormField>
          {resolve.error && <Alert tone="bad">{errorMessage(resolve.error)}</Alert>}
        </form>
      )}
    </Dialog>
  );
}
