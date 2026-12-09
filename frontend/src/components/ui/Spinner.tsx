import { Loader2 } from "lucide-react";
import { cn } from "@/lib/cn";

export function Spinner({
  size = "md",
  label = "Loading…",
  className,
}: {
  size?: "sm" | "md";
  label?: string;
  className?: string;
}) {
  return (
    <span role="status" className={cn("inline-flex items-center gap-2 text-muted", className)}>
      <Loader2 aria-hidden className={cn("animate-spin", size === "sm" ? "size-3.5" : "size-4")} />
      {label ? <span className="text-sm">{label}</span> : <span className="sr-only">Loading</span>}
    </span>
  );
}

export function PageLoading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex justify-center py-12">
      <Spinner label={label} />
    </div>
  );
}
