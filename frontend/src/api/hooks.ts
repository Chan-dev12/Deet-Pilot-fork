// TanStack Query hooks, one per endpoint in docs/architecture/api.md.
// Query keys are structured arrays from `qk`; mutations invalidate the keys they affect.
export { qk } from "./hooks/keys";
export * from "./hooks/core";
export * from "./hooks/mds";
export * from "./hooks/vendor";
export * from "./hooks/audit";

// ---- Typed variants added for the review pages (A5b) ---------------------------------------
// Same query keys as the loosely typed hooks, so caches and invalidation are shared.
import { useQueries, useQuery } from "@tanstack/react-query";
import { api } from "./client";
import type { DocumentContent, MdsHistoryEntry, RevisionDetail, Run } from "./types";
import { qk as keys } from "./hooks/keys";

/** GET /documents/{did}/content typed as the parsed row model. */
export function useParsedContent(did: string | null | undefined) {
  return useQuery({
    queryKey: keys.documentContent(did ?? ""),
    queryFn: () => api.get<DocumentContent>(`/documents/${did}/content`),
    enabled: !!did,
    staleTime: 5 * 60_000,
  });
}

/** GET /mds-revisions/{rid}/history typed as review/approval entries. */
export function useMdsHistory(rid: string | null | undefined) {
  return useQuery({
    queryKey: keys.revisionHistory(rid ?? ""),
    queryFn: () => api.get<MdsHistoryEntry[]>(`/mds-revisions/${rid}/history`),
    enabled: !!rid,
  });
}

/** GET /mds-revisions/{rid} including the backend's `equipment_id`. */
export function useRevisionDetail(rid: string | null | undefined) {
  return useQuery({
    queryKey: keys.revision(rid ?? ""),
    queryFn: () => api.get<RevisionDetail>(`/mds-revisions/${rid}`),
    enabled: !!rid,
  });
}

/** GET /offers/{oid}/compliance for several offers at once (cross-vendor comparison). */
export function useOffersCompliance(offerIds: string[]) {
  return useQueries({
    queries: offerIds.map((oid) => ({
      queryKey: keys.offerCompliance(oid),
      queryFn: () => api.get<Run | null>(`/offers/${oid}/compliance`),
    })),
  });
}
