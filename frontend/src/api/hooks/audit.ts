import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../client";
import type { AuditFilters, AuditPage, CommentItem } from "../types";
import { qk } from "./keys";

// ---- Audit and comments -----------------------------------------------------------------------

export function useAudit(filters: AuditFilters) {
  return useQuery({
    queryKey: qk.audit(filters),
    queryFn: () => api.get<AuditPage>("/audit", { ...filters }),
    placeholderData: (prev) => prev,
  });
}

export function useComments(entityType: string, entityId: string | null | undefined) {
  return useQuery({
    queryKey: qk.comments(entityType, entityId ?? ""),
    queryFn: () => api.get<CommentItem[]>("/comments", { entity_type: entityType, entity_id: entityId }),
    enabled: !!entityId,
  });
}

export function useAddComment() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { entity_type: string; entity_id: string; body: string }) =>
      api.post<CommentItem>("/comments", body),
    onSuccess: (_c, body) =>
      void qc.invalidateQueries({ queryKey: qk.comments(body.entity_type, body.entity_id) }),
  });
}
