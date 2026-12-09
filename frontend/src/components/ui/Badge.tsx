import type { HTMLAttributes } from "react";
import { cn } from "@/lib/cn";

export type Tone = "ok" | "bad" | "warn" | "neutral" | "accent";

export const toneClasses: Record<Tone, string> = {
  ok: "bg-ok-soft text-ok ring-green-200",
  bad: "bg-bad-soft text-bad ring-red-200",
  warn: "bg-warn-soft text-warn ring-amber-200",
  neutral: "bg-neutral-soft text-neutral ring-slate-200",
  accent: "bg-accent-soft text-accent ring-blue-200",
};

export function Badge({
  tone = "neutral",
  className,
  ...rest
}: HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ring-inset",
        toneClasses[tone],
        className,
      )}
      {...rest}
    />
  );
}
