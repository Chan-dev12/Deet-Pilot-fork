// TBE scoring configuration editor (DA-010 demonstration assumption; editable per project).
import { useEffect, useState, type FormEvent } from "react";
import { Save } from "lucide-react";
import { useCreateTbeConfig, useUpdateTbeConfig } from "@/api/hooks";
import type { TbeConfig, TbeConfigBody } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { DisabledReason, ProblemAlert } from "@/components/common";
import { Alert, Button, Card, CardBody, CardHeader, FormField, Input, Select } from "@/components/ui";
import { checkConfig } from "./configValidation";

type Group = "weights" | "severity_weights" | "completeness_credit";

const GROUPS: { key: Group; title: string; hint: string; fields: { key: string; label: string }[] }[] = [
  {
    key: "weights",
    title: "Criterion weights (sum = 100)",
    hint: "Share of the total score for each criterion.",
    fields: [
      { key: "technical_compliance", label: "Technical compliance (TC)" },
      { key: "deviation", label: "Deviation score (DS)" },
      { key: "completeness", label: "Completeness (CO)" },
    ],
  },
  {
    key: "severity_weights",
    title: "Severity weights (0–1)",
    hint: "Penalty factor of a confirmed deviation in DS.",
    fields: [
      { key: "minor", label: "Minor" },
      { key: "major", label: "Major" },
      { key: "critical", label: "Critical" },
    ],
  },
  {
    key: "completeness_credit",
    title: "Completeness credit (0–1)",
    hint: "Credit per classification in CO.",
    fields: [
      { key: "compliant", label: "Compliant" },
      { key: "deviating", label: "Deviating" },
      { key: "unclear", label: "Unclear" },
      { key: "missing", label: "Missing" },
    ],
  },
];

const toBody = (c: TbeConfig): TbeConfigBody => ({
  name: c.name,
  weights: { ...c.weights },
  severity_weights: { ...c.severity_weights },
  completeness_credit: { ...c.completeness_credit },
});

export function ConfigEditor({
  projectId,
  configs,
  selectedId,
  onSelect,
}: {
  projectId: string;
  configs: TbeConfig[];
  selectedId: string;
  onSelect: (id: string) => void;
}) {
  const { canEdit } = usePermissions();
  const create = useCreateTbeConfig(projectId);
  const update = useUpdateTbeConfig(projectId);
  const selected = configs.find((c) => c.id === selectedId) ?? configs[0];
  const [body, setBody] = useState<TbeConfigBody | null>(selected ? toBody(selected) : null);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => {
    if (selected) setBody(toBody(selected));
  }, [selected?.id]); // reload the form only when another configuration is chosen

  if (!selected || !body) return null;
  const check = checkConfig(body);
  const edit = (next: TbeConfigBody) => {
    setSaved(null);
    setBody(next);
  };
  const setValue = (group: Group, key: string, value: string) =>
    edit({ ...body, [group]: { ...body[group], [key]: value } } as TbeConfigBody);
  const valueOf = (group: Group, key: string) => (body[group] as Record<string, string>)[key] ?? "";

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    save(false);
  }

  function save(asNew: boolean) {
    if (!check.ok || !body) return;
    setSaved(null);
    const done = (c: TbeConfig) => {
      onSelect(c.id);
      setSaved(asNew ? `Saved as new configuration “${c.name}”.` : "Configuration saved.");
    };
    if (asNew) create.mutate(body, { onSuccess: done });
    else update.mutate({ cid: selected!.id, body }, { onSuccess: done });
  }

  const error = create.error ?? update.error;
  return (
    <Card>
      <CardHeader
        title="Scoring configuration"
        description="Weights and credits are a demonstration assumption (DA-010), not an approved evaluation method."
      />
      <CardBody>
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Configuration">
              {(props) => (
                <Select
                  {...props}
                  value={selected.id}
                  onChange={(e) => {
                    setSaved(null);
                    onSelect(e.target.value);
                  }}
                >
                  {configs.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </Select>
              )}
            </FormField>
            <FormField label="Name" required error={check.errors.name}>
              {(props) => (
                <Input
                  {...props}
                  value={body.name}
                  disabled={!canEdit}
                  onChange={(e) => edit({ ...body, name: e.target.value })}
                />
              )}
            </FormField>
          </div>
          {selected.assumption && (
            <p className="text-xs text-muted">Assumption reference: {selected.assumption}</p>
          )}
          <div className="grid grid-cols-3 gap-4">
            {GROUPS.map((g) => (
              <fieldset key={g.key} className="space-y-2 rounded-md border border-line p-3">
                <legend className="px-1 text-xs font-semibold text-slate-700">{g.title}</legend>
                <p className="text-xxs text-muted">{g.hint}</p>
                {g.fields.map((f) => (
                  <FormField key={f.key} label={f.label} error={check.errors[`${g.key}.${f.key}`]}>
                    {(props) => (
                      <Input
                        {...props}
                        inputMode="decimal"
                        className="h-8 font-mono"
                        value={valueOf(g.key, f.key)}
                        disabled={!canEdit}
                        onChange={(e) => setValue(g.key, f.key, e.target.value)}
                      />
                    )}
                  </FormField>
                ))}
                {g.key === "weights" && (
                  <p className={check.errors.weights ? "text-xs text-bad" : "text-xs text-ok"} role="status">
                    {check.errors.weights ?? `Sum: ${check.weightSum ?? "–"} ✓`}
                  </p>
                )}
              </fieldset>
            ))}
          </div>
          {canEdit ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" disabled={!check.ok} loading={update.isPending}>
                <Save aria-hidden className="size-4" />
                Save changes
              </Button>
              <Button variant="secondary" disabled={!check.ok} loading={create.isPending} onClick={() => save(true)}>
                Save as new configuration
              </Button>
              {!check.ok && <DisabledReason>Fix the highlighted values to save.</DisabledReason>}
            </div>
          ) : (
            <DisabledReason>Engineer role required to edit the configuration.</DisabledReason>
          )}
          {saved && <Alert tone="ok">{saved} Recalculate the evaluation to apply it.</Alert>}
          {error && <ProblemAlert error={error} title="Configuration not saved" />}
        </form>
      </CardBody>
    </Card>
  );
}
