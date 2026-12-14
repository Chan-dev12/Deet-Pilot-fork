// The current technical bid evaluation: create / recalculate, provisional banner (P13), scores,
// item matrix, explanations and formula, text, workflow and exports.
import { AlertTriangle, ArrowRight, Calculator, RefreshCw, Scale } from "lucide-react";
import { Link } from "react-router";
import { useCreateTbe, useTbeAction } from "@/api/hooks";
import type { Tbe, TbeConfig } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { useSelection } from "@/app/context";
import { DisabledReason, ExportButton, ProblemAlert } from "@/components/common";
import { Alert, Badge, Button, Card, CardBody, CardHeader, EmptyState, StatusBadge } from "@/components/ui";
import { ItemMatrix, ScoresTable } from "./ScoresTable";
import { TbeTextForm } from "./TbeTextForm";
import { TbeWorkflow } from "./TbeWorkflow";

/** Where the engineer confirms what keeps the TBE provisional (P13). Navigation only: nothing is confirmed here. */
function ConfirmLinks() {
  const { scopedHref } = useSelection();
  const cls = "inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline";
  return (
    <p className="mt-2 flex flex-wrap gap-4">
      <Link to={scopedHref("/compliance")} className={cls}>
        Confirm compliance results
        <ArrowRight aria-hidden className="size-3.5" />
      </Link>
      <Link to={scopedHref("/deviations")} className={cls}>
        Confirm deviation severities
        <ArrowRight aria-hidden className="size-3.5" />
      </Link>
    </p>
  );
}

export const TBE_NOTICE = "Technical evaluation only — not a commercial selection";

function Actions({ tbe, equipmentId, config }: { tbe: Tbe | null; equipmentId: string; config: TbeConfig | null }) {
  const { canEdit } = usePermissions();
  const create = useCreateTbe(equipmentId);
  const action = useTbeAction(equipmentId);
  if (!canEdit) return null;
  const canCreate = !!config && (!tbe || tbe.state !== "submitted");
  const configChanged = !!tbe && !!config && tbe.configuration.id !== config.id;
  const label = !tbe || tbe.state === "approved" ? "Create evaluation" : "Recalculate with selected configuration";
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap gap-2">
        <Button disabled={!canCreate} loading={create.isPending} onClick={() => config && create.mutate(config.id)}>
          <Calculator aria-hidden className="size-4" />
          {label}
        </Button>
        {tbe?.state === "draft" && !configChanged && (
          <Button
            variant="secondary"
            loading={action.isPending}
            onClick={() => action.mutate({ tid: tbe.id, action: "recalculate" })}
          >
            <RefreshCw aria-hidden className="size-4" />
            Recalculate
          </Button>
        )}
      </div>
      {tbe?.state === "submitted" && (
        <DisabledReason>A submitted evaluation cannot be recalculated.</DisabledReason>
      )}
      {configChanged && tbe?.state === "draft" && (
        <DisabledReason>
          The evaluation uses “{tbe.configuration.name}”; recalculating applies the selected configuration.
        </DisabledReason>
      )}
      {create.error && <ProblemAlert error={create.error} title="Evaluation not created" />}
      {action.error && <ProblemAlert error={action.error} title="Not recalculated" />}
    </div>
  );
}

export function EvaluationPanel({
  tbe,
  equipmentId,
  config,
}: {
  tbe: Tbe | null;
  equipmentId: string;
  config: TbeConfig | null;
}) {
  if (!tbe) {
    return (
      <Card>
        <EmptyState
          icon={Scale}
          title="No technical bid evaluation yet"
          action={<Actions tbe={null} equipmentId={equipmentId} config={config} />}
        >
          The evaluation scores each vendor offer's current compliance run with the selected configuration. It needs an
          approved MDS revision.
        </EmptyState>
      </Card>
    );
  }
  const fileBase = `TBE_${tbe.mds_revision_label.replace(/[^A-Za-z0-9]+/g, "_")}`;
  return (
    <Card>
      <CardHeader
        title={
          <span className="flex items-center gap-2">
            Technical bid evaluation
            <StatusBadge kind="tbe" value={tbe.state} />
            {tbe.provisional && (
              <Badge tone="warn">
                <AlertTriangle aria-hidden className="size-3.5" />
                Provisional
              </Badge>
            )}
          </span>
        }
        description={`Against ${tbe.mds_revision_label} · configuration “${tbe.configuration.name}”`}
        actions={
          <>
            <ExportButton
              path={`/tbe-evaluations/${tbe.id}/export`}
              query={{ format: "xlsx" }}
              fallbackName={`${fileBase}.xlsx`}
              label="Excel"
            />
            <ExportButton
              path={`/tbe-evaluations/${tbe.id}/export`}
              query={{ format: "pdf" }}
              fallbackName={`${fileBase}.pdf`}
              label="PDF"
            />
          </>
        }
      />
      <CardBody className="space-y-4">
        <Alert tone="info">{tbe.notice ?? TBE_NOTICE}.</Alert>
        {tbe.provisional && (
          <Alert tone="warn" title="PROVISIONAL — scores are not ranked">
            <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs">
              {tbe.provisional_reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
            <ConfirmLinks />
          </Alert>
        )}
        <Actions tbe={tbe} equipmentId={equipmentId} config={config} />
      </CardBody>
      <ScoresTable tbe={tbe} />
      <CardBody className="space-y-4">
        <details>
          <summary className="cursor-pointer text-sm font-medium text-slate-800">Score explanation per vendor</summary>
          <div className="mt-2 grid grid-cols-2 gap-3">
            {tbe.scores.map((s) => (
              <div key={s.offer_id} className="rounded-md border border-line p-3">
                <p className="text-sm font-semibold">{s.vendor_name}</p>
                <ul className="mt-1 space-y-0.5 font-mono text-xxs text-slate-700">
                  {s.explanation.map((line, i) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </details>
        <details>
          <summary className="cursor-pointer text-sm font-medium text-slate-800">Formula</summary>
          <ul className="mt-2 space-y-0.5 font-mono text-xxs text-slate-700">
            {tbe.formula_text.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </details>
        <details>
          <summary className="cursor-pointer text-sm font-medium text-slate-800">Classification per item</summary>
          <div className="mt-2">
            <ItemMatrix tbe={tbe} />
          </div>
        </details>
        <TbeTextForm tbe={tbe} equipmentId={equipmentId} />
        <TbeWorkflow tbe={tbe} equipmentId={equipmentId} />
      </CardBody>
    </Card>
  );
}
