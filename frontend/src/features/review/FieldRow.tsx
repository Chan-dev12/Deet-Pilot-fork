// One MDS field in the review list: value, provenance, attention reasons and the engineer's actions.
import { useState, type ReactNode } from "react";
import { AlertTriangle, Check, CheckCircle2, Edit3, ListTree, MinusCircle } from "lucide-react";
import { useFieldAction } from "@/api/hooks";
import type { FieldAction, MdsField } from "@/api/types";
import { ProblemAlert } from "@/components/common";
import { Badge, Button, ConfirmDialog, StatusBadge } from "@/components/ui";
import { cn } from "@/lib/cn";
import { valueWithUnit } from "@/lib/format";
import { ChooseSourceDialog } from "./ChooseSourceDialog";
import { CorrectDialog } from "./CorrectDialog";
import { DerivationCard } from "./DerivationCard";
import { needsAttention, sourceLabel } from "./lib";

type DialogKind = "correct" | "na" | "source" | null;

function Meta({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xxs text-muted uppercase">{label}</dt>
      <dd className="truncate font-mono text-xs text-slate-800">{children}</dd>
    </div>
  );
}

export function FieldRow({
  field,
  revisionId,
  equipmentId,
  editable,
  selected,
  onSelect,
}: {
  field: MdsField;
  revisionId: string;
  equipmentId: string;
  editable: boolean;
  selected: boolean;
  onSelect: () => void;
}) {
  const action = useFieldAction(revisionId, equipmentId);
  const [dialog, setDialog] = useState<DialogKind>(null);
  const run = (body: FieldAction) => action.mutateAsync({ field_key: field.field_key, body });
  const attention = needsAttention(field);

  return (
    <li
      id={`field-${field.field_key}`}
      className={cn(
        "scroll-mt-4 border-l-4 px-3 py-2.5",
        selected ? "border-accent bg-accent-soft/60" : attention ? "border-amber-400" : "border-transparent",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <button
          type="button"
          onClick={onSelect}
          aria-pressed={selected}
          className="min-w-0 text-left hover:text-accent"
          title="Show this field's source document"
        >
          <span className="block text-sm font-medium text-ink">
            {field.display_name}
            {field.required && (
              <span className="ml-1 text-xxs font-normal text-muted">(required)</span>
            )}
          </span>
          <span className="block font-mono text-sm text-slate-900">{field.display_value ?? "–"}</span>
        </button>
        <div className="flex shrink-0 flex-col items-end gap-1">
          <StatusBadge kind="field" value={field.status} />
          {field.reviewed ? (
            <Badge tone="ok" title={`Reviewed by ${field.reviewed_by_name ?? "–"}`}>
              <CheckCircle2 aria-hidden className="size-3.5" />
              Reviewed{field.reviewed_by_name ? ` · ${field.reviewed_by_name}` : ""}
            </Badge>
          ) : (
            <Badge tone="neutral">
              <MinusCircle aria-hidden className="size-3.5" />
              Not reviewed
            </Badge>
          )}
        </div>
      </div>

      <dl className="mt-1.5 grid grid-cols-3 gap-x-3 gap-y-1">
        <Meta label="Original">{valueWithUnit(field.original_value, field.original_unit)}</Meta>
        <Meta label="Normalised">
          {field.normalised_value
            ? valueWithUnit(field.normalised_value, field.normalised_unit)
            : (field.text_value ?? "–")}
        </Meta>
        <Meta label="Confidence">{field.confidence ?? "–"}</Meta>
        <div className="col-span-2 min-w-0">
          <dt className="text-xxs text-muted uppercase">Source</dt>
          <dd className="truncate text-xs text-slate-800" title={field.source?.quote ?? undefined}>
            {field.source ? `${field.source.document_name} · ${sourceLabel(field.source)}` : "No source"}
          </dd>
        </div>
        <div className="min-w-0">
          <dt className="text-xxs text-muted uppercase">Method</dt>
          <dd className="text-xs text-slate-800">{field.extraction_method_label ?? "–"}</dd>
        </div>
      </dl>

      {field.attention_reasons.length > 0 && (
        <ul className="mt-1.5 flex flex-wrap gap-1" aria-label="Attention reasons">
          {field.attention_reasons.map((r) => (
            <li key={r}>
              <Badge tone="warn">
                <AlertTriangle aria-hidden className="size-3" />
                {r}
              </Badge>
            </li>
          ))}
        </ul>
      )}
      {field.na_reason && <p className="mt-1 text-xs text-slate-700">N/A reason: {field.na_reason}</p>}
      {field.manual_reason && (
        <p className="mt-1 text-xs text-slate-700">Manual entry reason: {field.manual_reason}</p>
      )}

      {field.derivation && (
        <DerivationCard
          derivation={field.derivation}
          canDecide={editable}
          busy={action.isPending}
          onDecide={(accept) =>
            void run({ action: accept ? "accept_derivation" : "reject_derivation" }).catch(() => undefined)
          }
        />
      )}

      {editable && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {!field.reviewed && field.status !== "missing" && field.status !== "conflict" && (
            <Button
              size="sm"
              variant="secondary"
              loading={action.isPending && action.variables?.body.action === "mark_reviewed"}
              onClick={() => void run({ action: "mark_reviewed" }).catch(() => undefined)}
            >
              <Check aria-hidden className="size-3.5" />
              Mark reviewed
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={() => setDialog("correct")}>
            <Edit3 aria-hidden className="size-3.5" />
            Correct
          </Button>
          {field.status !== "not_applicable" && (
            <Button size="sm" variant="ghost" onClick={() => setDialog("na")}>
              <MinusCircle aria-hidden className="size-3.5" />
              Mark N/A
            </Button>
          )}
          {field.candidates_count > 0 && (
            <Button size="sm" variant="ghost" onClick={() => setDialog("source")}>
              <ListTree aria-hidden className="size-3.5" />
              Choose source ({field.candidates_count})
            </Button>
          )}
        </div>
      )}
      {action.error && !dialog && <ProblemAlert error={action.error} title="Action not applied" />}

      <CorrectDialog
        field={field}
        open={dialog === "correct"}
        onClose={() => setDialog(null)}
        onSubmit={(b) => run({ action: "correct", ...b })}
      />
      <ConfirmDialog
        open={dialog === "na"}
        onClose={() => setDialog(null)}
        title={`Mark ${field.display_name} as not applicable`}
        description="The field is shown as N/A in the MDS. Your reason is recorded in the audit history."
        confirmLabel="Mark N/A"
        reasonMinLength={5}
        onConfirm={(reason) => run({ action: "mark_na", reason })}
      />
      <ChooseSourceDialog
        equipmentId={equipmentId}
        field={field}
        open={dialog === "source"}
        onClose={() => setDialog(null)}
        onSubmit={(b) => run({ action: "choose_source", ...b })}
      />
    </li>
  );
}
