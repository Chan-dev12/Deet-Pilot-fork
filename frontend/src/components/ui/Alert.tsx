import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import { cn } from "@/lib/cn";
import { toneClasses } from "./Badge";

type AlertTone = "info" | "ok" | "warn" | "bad";

const icons = { info: Info, ok: CheckCircle2, warn: AlertTriangle, bad: XCircle } as const;
const tones = { info: toneClasses.accent, ok: toneClasses.ok, warn: toneClasses.warn, bad: toneClasses.bad };

export function Alert({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: AlertTone;
  title?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  const Icon = icons[tone];
  return (
    <div
      role={tone === "bad" ? "alert" : "status"}
      className={cn("flex gap-2.5 rounded-md px-3 py-2.5 text-sm ring-1 ring-inset", tones[tone], className)}
    >
      <Icon aria-hidden className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0 space-y-0.5">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className="text-slate-800">{children}</div>}
      </div>
    </div>
  );
}
