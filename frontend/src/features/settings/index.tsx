import { Bot, Cpu, Database, FileCode2 } from "lucide-react";
import { useSystemConfig, useSystemStatus } from "@/api/hooks";
import type { SystemConfig } from "@/api/types";
import { useSelection } from "@/app/context";
import { JsonView } from "@/components/JsonView";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { Badge, Card, CardBody, CardHeader } from "@/components/ui";
import { AssumptionsTable, ComplianceItemsTable, FieldSchemaTable, RulesTable } from "./configTables";
import { UnitPolicyCard } from "./UnitPolicyCard";

function SystemCard() {
  const status = useSystemStatus();
  return (
    <Card>
      <CardHeader title="System" />
      <CardBody>
        <QueryState query={status}>
          {(s) => {
            const ai = s.llm.mode === "ai" && s.llm.available;
            const LlmIcon = ai ? Bot : Cpu;
            return (
              <div className="space-y-4">
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-xs text-muted">Version</dt>
                    <dd>{s.version}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">Database</dt>
                    <dd className="flex items-center gap-1">
                      <Database aria-hidden className="size-3.5 text-slate-500" />
                      {s.database === "sqlite" ? "SQLite (default dev database)" : "PostgreSQL"}
                    </dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-xs text-muted">Field schema</dt>
                    <dd className="flex items-center gap-1">
                      <FileCode2 aria-hidden className="size-3.5 text-slate-500" />
                      {s.schema_label} <span className="text-muted">(v{s.schema_version})</span>
                    </dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-xs text-muted">Extraction / classification mode</dt>
                    <dd className="mt-0.5 flex items-center gap-2">
                      <Badge tone={ai ? "accent" : "neutral"}>
                        <LlmIcon aria-hidden className="size-3.5" />
                        {s.llm.label}
                      </Badge>
                      {s.llm.model && <span className="text-xs text-muted">Model: {s.llm.model}</span>}
                      <span className="text-xs text-muted">{s.llm.available ? "Reachable" : "Not reachable"}</span>
                    </dd>
                  </div>
                </dl>
                <div className="rounded-md bg-slate-50 p-3 text-xs text-slate-700">
                  <p className="font-semibold">Enabling local AI (optional)</p>
                  <p className="mt-1">
                    Without a model, extraction uses the deterministic rule-based fallback and is labelled
                    “Rule-based extraction (no AI)” / “Pattern check (no AI)”. To use a self-hosted model,
                    install Ollama on this machine, run <code>ollama serve</code> and{" "}
                    <code>ollama pull qwen3:4b</code>, set <code>DSP_LLM_MODEL</code> in the backend
                    environment and restart the backend. The backend only calls allow-listed local hosts
                    (D24); no third-party AI service is used.
                  </p>
                </div>
              </div>
            );
          }}
        </QueryState>
      </CardBody>
    </Card>
  );
}

type Row = Record<string, unknown>;

/** Accepts a list, or a YAML document object carrying the list under one of `keys`. */
function asRows(value: unknown, ...keys: string[]): Row[] {
  let list: unknown = value;
  if (!Array.isArray(list) && list && typeof list === "object") {
    const obj = list as Row;
    list = keys.map((k) => obj[k]).find(Array.isArray) ?? [];
  }
  return Array.isArray(list) ? (list.filter((v) => v && typeof v === "object") as Row[]) : [];
}

function ConfigSections({ config }: { config: SystemConfig }) {
  // Field schema may be top-level (api.md) or nested under `schema`.
  const schema = (config.schema && typeof config.schema === "object" ? config.schema : config) as Row;
  const groups = asRows(schema.groups) as { key: string; name: string }[];
  const fields = asRows(schema.fields);
  const groupNames = Object.fromEntries(groups.map((g) => [g.key, g.name]));
  const allRules = asRows(config.rules, "rules");
  const validation = config.validation_rules
    ? asRows(config.validation_rules, "rules")
    : allRules.filter((r) => String(r.id ?? "").startsWith("VAL-"));
  const derivation = config.derivation_rules
    ? asRows(config.derivation_rules, "rules")
    : allRules.filter((r) => String(r.id ?? "").startsWith("DRV-"));
  const tbeDefault = config.tbe_default ?? config.tbe ?? null;
  const schemaLabel = typeof schema.label === "string" ? schema.label : null;

  return (
    <>
      <Card>
        <CardHeader
          title="Demo assumptions register"
          description="Labelled, editable assumptions pending mentor confirmation. They are not industry requirements."
        />
        <AssumptionsTable items={config.demo_assumptions ?? []} />
      </Card>
      <Card>
        <CardHeader title="Validation rules" description="Rules with status “proposed” never run." />
        <RulesTable rules={validation} />
      </Card>
      <Card>
        <CardHeader title="Derivation rules" description="Derivations only propose values; an engineer must accept them." />
        <RulesTable rules={derivation} />
      </Card>
      <Card>
        <CardHeader title="Compliance items" description="Only active items are checked (DA-005). Every other field is listed as not checked." />
        <ComplianceItemsTable items={asRows(config.compliance_items, "items")} />
      </Card>
      <Card>
        <CardHeader title="TBE default configuration" description="Technical evaluation only — not a commercial selection." />
        <CardBody>
          <JsonView label="Default weights and credits" value={tbeDefault} />
        </CardBody>
      </Card>
      <Card>
        <CardHeader
          title="Field schema"
          description={`${schemaLabel ? `${schemaLabel}. ` : ""}${fields.length} fields in ${groups.length} groups.`}
        />
        <FieldSchemaTable fields={fields} groupNames={groupNames} />
      </Card>
    </>
  );
}

export function SettingsPage() {
  const { projectId } = useSelection();
  const config = useSystemConfig();
  return (
    <>
      <PageHeader
        title="Settings"
        description="Read-only view of the system configuration. Domain configuration lives in versioned YAML files in backend/config."
      />
      <div className="space-y-5">
        <div className="grid grid-cols-2 gap-5">
          <SystemCard />
          <UnitPolicyCard projectId={projectId} />
        </div>
        <QueryState query={config} loadingLabel="Loading configuration…">
          {(c) => <ConfigSections config={c} />}
        </QueryState>
      </div>
    </>
  );
}

