// Engineer confirmation of a deviation's severity (proposed from configuration, DA-009).
import { useEffect, useId, useState, type FormEvent } from "react";
import { errorMessage } from "@/api/client";
import type { Deviation, DeviationSeverity } from "@/api/types";
import { Alert, Button, Dialog, FormField, Select, Textarea } from "@/components/ui";

const SEVERITIES: { value: DeviationSeverity; label: string }[] = [
  { value: "minor", label: "Minor" },
  { value: "major", label: "Major" },
  { value: "critical", label: "Critical" },
];

export function ConfirmSeverityDialog({
  deviation,
  open,
  onClose,
  onSubmit,
}: {
  deviation: Deviation;
  open: boolean;
  onClose: () => void;
  onSubmit: (severity: DeviationSeverity, comment: string | undefined) => Promise<unknown>;
}) {
  const formId = useId();
  const [severity, setSeverity] = useState<DeviationSeverity>("major");
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setSeverity(deviation.severity ?? deviation.proposed_severity ?? "major");
    setComment(deviation.engineer_comment ?? "");
    setError(null);
    setBusy(false);
  }, [open, deviation.id]); // reset only when (re)opened, not on background refetch

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit(severity, comment.trim() || undefined);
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
      title={`Confirm severity · ${deviation.number}`}
      description={`${deviation.vendor_name}: ${deviation.title}. The proposed severity is a demonstration assumption (DA-009); your decision is audited.`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} loading={busy}>
            Confirm severity
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} className="space-y-3">
        <p className="text-xs text-slate-700">
          Proposed: <span className="font-semibold">{deviation.proposed_severity ?? "none"}</span>
        </p>
        <FormField label="Severity" required>
          {(props) => (
            <Select
              {...props}
              data-autofocus
              value={severity}
              onChange={(e) => setSeverity(e.target.value as DeviationSeverity)}
            >
              {SEVERITIES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </Select>
          )}
        </FormField>
        <FormField label="Engineer comment" hint="Optional. Recorded with the confirmation.">
          {(props) => <Textarea {...props} value={comment} onChange={(e) => setComment(e.target.value)} />}
        </FormField>
        {error && <Alert tone="bad">{error}</Alert>}
      </form>
    </Dialog>
  );
}
