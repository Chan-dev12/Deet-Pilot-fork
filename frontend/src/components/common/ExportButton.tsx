import { useState } from "react";
import { Download } from "lucide-react";
import { downloadFile, errorMessage } from "@/api/client";
import { Button } from "@/components/ui";

type Query = Record<string, string | number | boolean | null | undefined>;

/** Authenticated file download (xlsx/pdf export) with a busy state and an inline error. */
export function ExportButton({
  path,
  query,
  fallbackName,
  label,
  size = "sm",
  variant = "secondary",
  disabled,
  title,
}: {
  path: string;
  query?: Query;
  fallbackName: string;
  label: string;
  size?: "sm" | "md";
  variant?: "primary" | "secondary" | "ghost";
  disabled?: boolean;
  title?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      await downloadFile(path, query, fallbackName);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className="inline-flex flex-col items-start gap-0.5">
      <Button
        size={size}
        variant={variant}
        loading={busy}
        disabled={disabled}
        title={title}
        onClick={() => void run()}
      >
        {!busy && <Download aria-hidden className="size-3.5" />}
        {label}
      </Button>
      {error && (
        <span role="alert" className="max-w-64 text-xxs text-bad">
          {error}
        </span>
      )}
    </span>
  );
}
