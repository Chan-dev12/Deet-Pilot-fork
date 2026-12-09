// Engineer override of a compliance classification (reason >= 10 characters, P4/P7).
import { useEffect, useId, useState, type FormEvent } from "react";
import { errorMessage } from "@/api/client";
import type { Classification, ComplianceResult } from "@/api/types";
import { Alert, Button, Dialog, FormField, Select, StatusBadge, Textarea } from "@/components/ui";

const MIN_REASON = 10;
const OPTIONS: { value: Classification; label: string }[] = [
  { value: "compliant", label: "Compliant" },
  { value: "deviating", label: "Deviating" },
  { value: "unclear", label: "Unclear" },
  { value: "missing", label: "Missing" },
];

export function OverrideDialog({
  result,
  open,
  onClose,
  onSubmit,
}: {
  result: ComplianceResult;
  open: boolean;
  onClose: () => void;
  onSubmit: (classification: Classification, reason: string) => Promise<unknown>;
}) {
  const formId = useId();
  const options = OPTIONS.filter((o) => o.value !== result.effective_classification);
  const [classification, setClassification] = useState<Classification>(options[0]?.value ?? "unclear");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setClassification(options[0]?.value ?? "unclear");
    setReason("");
    setError(null);
    setBusy(false);
  }, [open, result.id]); // reset only when (re)opened, not on background refetch

  const ok = reason.trim().length >= MIN_REASON;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ok) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit(classification, reason.trim());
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
      title={`Override: ${result.title}`}
      description="The system classification is kept for the record; your classification and reason are audited."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} loading={busy} disabled={!ok}>
            Override
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} className="space-y-3">
        <p className="flex items-center gap-2 text-xs text-slate-700">
          Current classification: <StatusBadge kind="classification" value={result.effective_classification} />
        </p>
        <FormField label="New classification" required>
          {(props) => (
            <Select
              {...props}
              data-autofocus
              value={classification}
              onChange={(e) => setClassification(e.target.value as Classification)}
            >
              {options.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
          )}
        </FormField>
        <FormField label="Reason" required hint={`At least ${MIN_REASON} characters. Recorded in the audit history.`}>
          {(props) => (
            <Textarea {...props} value={reason} onChange={(e) => setReason(e.target.value)} required />
          )}
        </FormField>
        {classification === "deviating" && (
          <Alert tone="info">A deviation record is opened with the configured proposed severity (DA-009).</Alert>
        )}
        {error && <Alert tone="bad">{error}</Alert>}
      </form>
    </Dialog>
  );
}
