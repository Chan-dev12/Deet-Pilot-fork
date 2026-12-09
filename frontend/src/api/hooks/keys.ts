// Structured query keys and shared invalidation helpers for the TanStack Query hooks.
import type { QueryClient } from "@tanstack/react-query";
import type { AuditFilters, Job } from "../types";

export const qk = {
  me: ["auth", "me"] as const,
  systemStatus: ["system", "status"] as const,
  systemConfig: ["system", "config"] as const,
  users: ["users"] as const,
  dashboard: ["dashboard"] as const,
  projects: ["projects"] as const,
  project: (pid: string) => ["projects", pid] as const,
  projectEquipment: (pid: string) => ["projects", pid, "equipment"] as const,
  projectDocuments: (pid: string, filters: { equipment_id?: string; role?: string } = {}) =>
    ["projects", pid, "documents", filters] as const,
  projectDocumentsAll: (pid: string) => ["projects", pid, "documents"] as const,
  projectVendors: (pid: string) => ["projects", pid, "vendors"] as const,
  projectTbeConfigs: (pid: string) => ["projects", pid, "tbe-configurations"] as const,
  equipment: (eid: string) => ["equipment", eid] as const,
  workflow: (eid: string) => ["equipment", eid, "workflow"] as const,
  extractedFields: (eid: string) => ["equipment", eid, "extracted-fields"] as const,
  conflicts: (eid: string) => ["equipment", eid, "conflicts"] as const,
  mds: (eid: string) => ["equipment", eid, "mds"] as const,
  offers: (eid: string) => ["equipment", eid, "offers"] as const,
  clarifications: (eid: string) => ["equipment", eid, "clarifications"] as const,
  deviations: (eid: string) => ["equipment", eid, "deviations"] as const,
  tbe: (eid: string) => ["equipment", eid, "tbe"] as const,
  document: (did: string) => ["documents", did] as const,
  documentContent: (did: string) => ["documents", did, "content"] as const,
  job: (jid: string) => ["jobs", jid] as const,
  revision: (rid: string) => ["mds-revisions", rid] as const,
  gate: (rid: string) => ["mds-revisions", rid, "gate"] as const,
  revisionHistory: (rid: string) => ["mds-revisions", rid, "history"] as const,
  offer: (oid: string) => ["offers", oid] as const,
  offerCompliance: (oid: string) => ["offers", oid, "compliance"] as const,
  run: (runId: string) => ["compliance-runs", runId] as const,
  audit: (filters: AuditFilters) => ["audit", filters] as const,
  comments: (entityType: string, entityId: string) => ["comments", entityType, entityId] as const,
};

/** Equipment-scoped data changes ripple into the dashboard, workflow and summaries. */
export function invalidateEquipment(qc: QueryClient, eid: string | null | undefined): void {
  if (eid) void qc.invalidateQueries({ queryKey: qk.equipment(eid) });
  void qc.invalidateQueries({ queryKey: ["projects"] });
  void qc.invalidateQueries({ queryKey: qk.dashboard });
  void qc.invalidateQueries({ queryKey: ["audit"] });
}

export const POLL_MS = 1500;
export const isActiveJob = (job: Job | null | undefined) =>
  job?.status === "queued" || job?.status === "running";
