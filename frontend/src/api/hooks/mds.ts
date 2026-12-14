import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../client";
import type { FieldAction, Gate, MdsField, MdsOverview, ReviewEntry, Revision } from "../types";
import { invalidateEquipment, qk } from "./keys";

// ---- MDS ---------------------------------------------------------------------------

export function useMds(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.mds(eid ?? ""),
    queryFn: () => api.get<MdsOverview>(`/equipment/${eid}/mds`),
    enabled: !!eid,
    // Approval state gates other pages (vendor offers, TBE) and is changed by another user (the
    // approver), so it is re-read on every page visit rather than served from the 10 s cache.
    staleTime: 0,
  });
}

export function useCreateDraft(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<Revision>(`/equipment/${eid}/mds/drafts`),
    onSuccess: () => invalidateEquipment(qc, eid),
  });
}

export function useRevision(rid: string | null | undefined) {
  return useQuery({
    queryKey: qk.revision(rid ?? ""),
    queryFn: () => api.get<Revision>(`/mds-revisions/${rid}`),
    enabled: !!rid,
  });
}

export function useGate(rid: string | null | undefined) {
  return useQuery({
    queryKey: qk.gate(rid ?? ""),
    queryFn: () => api.get<Gate>(`/mds-revisions/${rid}/gate`),
    enabled: !!rid,
  });
}

export function useRevisionHistory(rid: string | null | undefined) {
  return useQuery({
    queryKey: qk.revisionHistory(rid ?? ""),
    queryFn: () => api.get<ReviewEntry[]>(`/mds-revisions/${rid}/history`),
    enabled: !!rid,
  });
}

export function useFieldAction(rid: string, eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { field_key: string; body: FieldAction }) =>
      api.post<MdsField>(`/mds-revisions/${rid}/fields/${args.field_key}`, args.body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["mds-revisions", rid] });
      invalidateEquipment(qc, eid);
    },
  });
}

type RevisionAction = "validate" | "submit" | "approve" | "return" | "discard" | "issue" | "new-draft";

/** POST /mds-revisions/{rid}/{action}; the body depends on the action (see api.md). */
export function useRevisionAction(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { rid: string; action: RevisionAction; body?: Record<string, unknown> }) =>
      api.post<Revision>(`/mds-revisions/${args.rid}/${args.action}`, args.body),
    onSuccess: (_rev, args) => {
      void qc.invalidateQueries({ queryKey: ["mds-revisions", args.rid] });
      invalidateEquipment(qc, eid);
    },
  });
}
