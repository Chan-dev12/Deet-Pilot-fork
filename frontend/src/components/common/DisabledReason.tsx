import type { ReactNode } from "react";
import { Info } from "lucide-react";

/** Short explanation next to a disabled action, so a disabled button never looks broken. */
export function DisabledReason({ children }: { children: ReactNode }) {
  return (
    <p className="flex items-start gap-1 text-xxs text-muted">
      <Info aria-hidden className="mt-0.5 size-3 shrink-0" />
      <span>{children}</span>
    </p>
  );
}
