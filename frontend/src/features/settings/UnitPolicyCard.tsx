import { useEffect, useState } from "react";
import { errorMessage } from "@/api/client";
import { useProject, useUpdateProject } from "@/api/hooks";
import type { HpMeans } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { Alert, Button, Card, CardBody, CardHeader } from "@/components/ui";
import { UnitPolicyField } from "@/features/projects/UnitPolicyField";

/** Edit the selected project's unit policy (PATCH /projects/{pid}); engineers and above. */
export function UnitPolicyCard({ projectId }: { projectId: string | null }) {
  const { canEdit } = usePermissions();
  const project = useProject(projectId);
  const update = useUpdateProject(projectId ?? "");
  const current = project.data?.settings?.hp_means ?? null;
  const [value, setValue] = useState<HpMeans | null>(current);

  useEffect(() => setValue(current), [current]);

  return (
    <Card>
      <CardHeader
        title="Project unit policy"
        description={project.data ? `${project.data.code} · ${project.data.name}` : "Select a project in the top bar to edit its policy."}
      />
      <CardBody className="space-y-3">
        {projectId && project.data ? (
          <>
            <UnitPolicyField value={value} onChange={setValue} disabled={!canEdit} />
            {!canEdit && <p className="text-xs text-muted">Only engineers, approvers and admins can change the unit policy.</p>}
            {update.error && <Alert tone="bad">{errorMessage(update.error)}</Alert>}
            {update.isSuccess && value === current && <Alert tone="ok">Unit policy saved.</Alert>}
            {canEdit && (
              <div className="flex justify-end">
                <Button
                  loading={update.isPending}
                  disabled={value === current}
                  onClick={() => update.mutate({ settings: { ...project.data!.settings, hp_means: value } })}
                >
                  Save unit policy
                </Button>
              </div>
            )}
          </>
        ) : (
          <p className="text-sm text-muted">No project selected.</p>
        )}
      </CardBody>
    </Card>
  );
}
