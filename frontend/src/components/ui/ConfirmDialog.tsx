import { useEffect, useId, useState, type FormEvent, type ReactNode } from "react";
import { errorMessage } from "@/api/client";
import { Alert } from "./Alert";
import { Button } from "./Button";
import { Dialog } from "./Dialog";
import { FormField, Textarea } from "./Field";

/**
 * Confirmation dialog with an optional mandatory reason (audit trail, P7).
 * `onConfirm` receives the trimmed reason; reject/throw to keep the dialog open with the error shown.
 */
export function ConfirmDialog({
  open,
  onClose,
  title,
  description,
  confirmLabel = "Confirm",
  tone = "primary",
  reasonLabel = "Reason",
  reasonMinLength,
  reasonHint,
  onConfirm,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  confirmLabel?: string;
  tone?: "primary" | "danger";
  reasonLabel?: string;
  /** When set, a reason of at least this many characters is required. */
  reasonMinLength?: number;
  reasonHint?: ReactNode;
  onConfirm: (reason: string) => Promise<unknown>;
  children?: ReactNode;
}) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const needsReason = reasonMinLength !== undefined;
  const trimmed = reason.trim();
  const reasonOk = !needsReason || trimmed.length >= reasonMinLength;

  useEffect(() => {
    if (open) {
      setReason("");
      setError(null);
      setBusy(false);
    }
  }, [open]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!reasonOk) return;
    setBusy(true);
    setError(null);
    try {
      await onConfirm(trimmed);
      onClose();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  const formId = useId();
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={title}
      description={description}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button
            type="submit"
            form={formId}
            variant={tone === "danger" ? "danger" : "primary"}
            loading={busy}
            disabled={!reasonOk}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} className="space-y-3">
        {children}
        {needsReason && (
          <FormField
            label={reasonLabel}
            required
            hint={reasonHint ?? `At least ${reasonMinLength} characters. Recorded in the audit history.`}
          >
            {(props) => (
              <Textarea
                {...props}
                data-autofocus
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                minLength={reasonMinLength}
                required
              />
            )}
          </FormField>
        )}
        {error && <Alert tone="bad">{error}</Alert>}
      </form>
    </Dialog>
  );
}
