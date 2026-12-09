import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useJob } from "@/api/hooks";
import { qk } from "@/api/hooks";
import type { Job } from "@/api/types";
import { StatusBadge } from "@/components/ui";

/**
 * Shows a job's status. While queued/running it polls GET /jobs/{id} every 1.5 s; when the job
 * finishes it refreshes the project's documents and the equipment data that the job changed.
 */
export function JobStatus({
  job,
  projectId,
  equipmentId,
}: {
  job: Job;
  projectId: string;
  equipmentId: string | null;
}) {
  const active = job.status === "queued" || job.status === "running";
  const live = useJob(active ? job.id : null);
  const current = live.data ?? job;
  const qc = useQueryClient();
  const wasActive = useRef(active);

  useEffect(() => {
    const nowActive = current.status === "queued" || current.status === "running";
    if (wasActive.current && !nowActive) {
      void qc.invalidateQueries({ queryKey: qk.projectDocumentsAll(projectId) });
      if (equipmentId) void qc.invalidateQueries({ queryKey: qk.equipment(equipmentId) });
      void qc.invalidateQueries({ queryKey: qk.dashboard });
    }
    wasActive.current = nowActive;
  }, [current.status, qc, projectId, equipmentId]);

  return (
    <div className="space-y-0.5">
      <StatusBadge kind="job" value={current.status} />
      {current.status === "failed" && current.error && (
        <p className="max-w-56 text-xs text-bad">{current.error}</p>
      )}
    </div>
  );
}
