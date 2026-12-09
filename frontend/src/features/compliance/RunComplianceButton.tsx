// Starts a compliance run (POST /offers/{oid}/compliance-runs -> Job), polls the job until it
// finishes, then refreshes the offer, its matrix and the registers.
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { invalidateEquipment, isActiveJob } from "@/api/hooks/keys";
import { useJob, useStartComplianceRun } from "@/api/hooks";
import { usePermissions } from "@/app/auth";
import { ProblemAlert } from "@/components/common";
import { Button, StatusBadge } from "@/components/ui";

export function RunComplianceButton({
  equipmentId,
  offerId,
  hasRun,
}: {
  equipmentId: string;
  offerId: string;
  hasRun: boolean;
}) {
  const { canEdit } = usePermissions();
  const qc = useQueryClient();
  const start = useStartComplianceRun(equipmentId);
  const [jobId, setJobId] = useState<string | null>(null);
  const job = useJob(jobId);
  const active = isActiveJob(job.data) || start.isPending;
  const wasActive = useRef(false);

  useEffect(() => {
    if (!job.data) return;
    const nowActive = isActiveJob(job.data);
    if (wasActive.current && !nowActive) {
      void qc.invalidateQueries({ queryKey: ["offers"] });
      void qc.invalidateQueries({ queryKey: ["compliance-runs"] });
      invalidateEquipment(qc, equipmentId);
    }
    wasActive.current = nowActive;
  }, [job.data, qc, equipmentId]);

  if (!canEdit) return null;
  return (
    <div className="flex flex-col items-start gap-1">
      <Button
        size="sm"
        variant={hasRun ? "secondary" : "primary"}
        loading={active}
        onClick={() =>
          start.mutate(offerId, {
            onSuccess: (j) => {
              // Refresh on completion even if the first poll already sees the finished job.
              wasActive.current = true;
              setJobId(j.id);
            },
          })
        }
      >
        {!active && <Play aria-hidden className="size-3.5" />}
        {hasRun ? "Re-run compliance" : "Run compliance"}
      </Button>
      {job.data && (job.data.status !== "succeeded" || active) && (
        <StatusBadge kind="job" value={job.data.status} />
      )}
      {job.data?.status === "failed" && job.data.error && (
        <p className="max-w-56 text-xxs text-bad">{job.data.error}</p>
      )}
      {start.error && <ProblemAlert error={start.error} title="Run not started" />}
    </div>
  );
}
