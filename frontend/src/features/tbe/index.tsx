// Technical Bid Evaluation: configurable technical scoring of vendor offers. Scores stay
// provisional and unranked until every compliance result and deviation severity is confirmed (P13).
import { useState } from "react";
import { useTbe, useTbeConfigs } from "@/api/hooks";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { ConfigEditor } from "./ConfigEditor";
import { EvaluationPanel, TBE_NOTICE } from "./EvaluationPanel";

function TbeBody({ projectId, equipmentId }: { projectId: string; equipmentId: string }) {
  const configs = useTbeConfigs(projectId);
  const tbe = useTbe(equipmentId);
  const [picked, setPicked] = useState<string | null>(null);
  return (
    <QueryState query={configs} loadingLabel="Loading configurations…">
      {(list) => (
        <QueryState query={tbe} loadingLabel="Loading evaluation…">
          {(evaluation) => {
            const selectedId = picked ?? evaluation?.configuration.id ?? list[0]?.id ?? "";
            const config = list.find((c) => c.id === selectedId) ?? list[0] ?? null;
            return (
              <div className="space-y-4">
                <EvaluationPanel tbe={evaluation} equipmentId={equipmentId} config={config} />
                {list.length > 0 && (
                  <ConfigEditor
                    projectId={projectId}
                    configs={list}
                    selectedId={config?.id ?? ""}
                    onSelect={setPicked}
                  />
                )}
              </div>
            );
          }}
        </QueryState>
      )}
    </QueryState>
  );
}

export function TbePage() {
  return (
    <>
      <PageHeader
        title="Technical Bid Evaluation"
        description={`${TBE_NOTICE}. Scores stay provisional and unranked until every compliance result and deviation severity is confirmed by an engineer.`}
      />
      <RequireSelection equipment>
        {({ projectId, equipmentId }) => <TbeBody projectId={projectId} equipmentId={equipmentId!} />}
      </RequireSelection>
    </>
  );
}
