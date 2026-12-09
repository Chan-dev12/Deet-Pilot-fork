import { ArrowRight, Ban, CheckCircle2, CircleDashed, CircleDot, type LucideIcon } from "lucide-react";
import { Fragment } from "react";
import { useWorkflow } from "@/api/hooks";
import type { WorkflowState } from "@/api/types";
import { cn } from "@/lib/cn";
import { QueryState } from "./QueryState";

const STATE_STYLE: Record<WorkflowState, { icon: LucideIcon; label: string; box: string; text: string }> = {
  completed: { icon: CheckCircle2, label: "Completed", box: "border-green-300 bg-ok-soft", text: "text-ok" },
  active: { icon: CircleDot, label: "Active", box: "border-blue-400 bg-accent-soft", text: "text-accent" },
  pending: { icon: CircleDashed, label: "Pending", box: "border-slate-200 bg-white", text: "text-slate-500" },
  blocked: { icon: Ban, label: "Blocked", box: "border-red-300 bg-bad-soft", text: "text-bad" },
};

/** The five-stage workflow from GET /equipment/{eid}/workflow, as an ordered list with icon + text. */
export function WorkflowStages({ equipmentId }: { equipmentId: string }) {
  const query = useWorkflow(equipmentId);
  return (
    <QueryState query={query} loadingLabel="Loading workflow…">
      {(wf) => (
        <ol className="flex items-stretch gap-1.5" aria-label="Workflow stages">
          {wf.stages.map((stage, i) => {
            const style = STATE_STYLE[stage.state] ?? STATE_STYLE.pending;
            const Icon = style.icon;
            return (
              <Fragment key={stage.key}>
                {i > 0 && (
                  <li aria-hidden className="flex items-center text-slate-300">
                    <ArrowRight className="size-4" />
                  </li>
                )}
                <li className={cn("min-w-0 flex-1 rounded-md border px-3 py-2", style.box)}>
                  <p className="text-xxs font-medium text-slate-500">Stage {i + 1}</p>
                  <p className="truncate text-sm font-semibold text-ink" title={stage.title}>
                    {stage.title}
                  </p>
                  <p className={cn("mt-1 flex items-center gap-1 text-xs font-medium", style.text)}>
                    <Icon aria-hidden className="size-3.5 shrink-0" />
                    {style.label}
                  </p>
                  {stage.detail && <p className="mt-0.5 text-xs text-slate-600">{stage.detail}</p>}
                </li>
              </Fragment>
            );
          })}
        </ol>
      )}
    </QueryState>
  );
}
