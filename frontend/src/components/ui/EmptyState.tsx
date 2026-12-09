import type { ReactNode } from "react";
import { Inbox, type LucideIcon } from "lucide-react";

/** Explains why a view is empty and what the next step is. */
export function EmptyState({
  title,
  children,
  icon: Icon = Inbox,
  action,
}: {
  title: ReactNode;
  children?: ReactNode;
  icon?: LucideIcon;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center px-6 py-10 text-center">
      <Icon aria-hidden className="size-8 text-slate-400" />
      <p className="mt-3 text-sm font-semibold text-slate-800">{title}</p>
      {children && <div className="mt-1 max-w-md text-sm text-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
