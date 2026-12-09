// "Correct" a field value: a manual entry with the engineer's reason (P1 manual_entry, P7 audit).
// The backend normalises the value deterministically and rejects ambiguous units (P5).
import { useEffect, useId, useState, type FormEvent } from "react";
import { errorMessage } from "@/api/client";
import type { MdsField } from "@/api/types";
import { Alert, Button, Dialog, FormField, Input, Textarea } from "@/components/ui";

const MIN_REASON = 5;

export function CorrectDialog({
  field,
  open,
  onClose,
  onSubmit,
}: {
  field: MdsField;
  open: boolean;
  onClose: () => void;
  onSubmit: (body: { value: string; unit?: string; reason: string }) => Promise<unknown>;
}) {
  const formId = useId();
  const isQuantity = field.value_type === "quantity";
  const [value, setValue] = useState("");
  const [unit, setUnit] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setValue(field.original_value ?? field.text_value ?? "");
    setUnit(field.original_unit ?? field.normalised_unit ?? "");
    setReason("");
    setError(null);
    setBusy(false);
  }, [open, field.field_key]); // reset only when (re)opened, not on background refetch

  const ok = value.trim().length > 0 && reason.trim().length >= MIN_REASON;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ok) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit({
        value: value.trim(),
        unit: isQuantity && unit.trim() ? unit.trim() : undefined,
        reason: reason.trim(),
      });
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
      title={`Correct ${field.display_name}`}
      description="Recorded as a manual entry with your name and reason. The original extracted value is kept."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} loading={busy} disabled={!ok}>
            Save correction
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} className="space-y-3">
        <div className="grid grid-cols-[2fr_1fr] gap-3">
          <FormField
            label="Value"
            required
            className={isQuantity ? undefined : "col-span-2"}
            hint={
              field.value_type === "expression"
                ? "Enter the requirement as written, e.g. 1.5 × MAWP."
                : "Entered exactly as you type it."
            }
          >
            {(props) => (
              <Input {...props} data-autofocus value={value} onChange={(e) => setValue(e.target.value)} required />
            )}
          </FormField>
          {isQuantity && (
            <FormField label="Unit" hint="As written, e.g. m3/h, barg, °C.">
              {(props) => <Input {...props} value={unit} onChange={(e) => setUnit(e.target.value)} />}
            </FormField>
          )}
        </div>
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
