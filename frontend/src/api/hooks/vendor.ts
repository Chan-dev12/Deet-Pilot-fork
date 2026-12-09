import { type QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiUpload } from "../client";
import type {
  Clarification,
  ClarificationPatchResult,
  ClarificationStatus,
  Classification,
  ComplianceResult,
  Deviation,
  DeviationSeverity,
  Job,
  Offer,
  OfferDetail,
  Run,
  Tbe,
  TbeConfig,
  Vendor,
} from "../types";
import { invalidateEquipment, qk } from "./keys";

// ---- Vendors, offers, compliance -------------------------------------------------------

export function useVendors(pid: string | null | undefined) {
  return useQuery({
    queryKey: qk.projectVendors(pid ?? ""),
    queryFn: () => api.get<Vendor[]>(`/projects/${pid}/vendors`),
    enabled: !!pid,
  });
}

export function useCreateVendor(pid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => api.post<Vendor>(`/projects/${pid}/vendors`, { name }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: qk.projectVendors(pid) }),
  });
}

export function useOffers(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.offers(eid ?? ""),
    queryFn: () => api.get<Offer[]>(`/equipment/${eid}/offers`),
    enabled: !!eid,
  });
}

export function useUploadOffer(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { file: File; vendor_name: string; reference?: string }) =>
      apiUpload<Offer>(`/equipment/${eid}/offers`, args.file, {
        vendor_name: args.vendor_name,
        reference: args.reference,
      }),
    onSuccess: () => invalidateEquipment(qc, eid),
  });
}

export function useOffer(oid: string | null | undefined) {
  return useQuery({
    queryKey: qk.offer(oid ?? ""),
    queryFn: () => api.get<OfferDetail>(`/offers/${oid}`),
    enabled: !!oid,
  });
}

export function useStartComplianceRun(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (oid: string) => api.post<Job>(`/offers/${oid}/compliance-runs`),
    onSuccess: (_job, oid) => {
      void qc.invalidateQueries({ queryKey: qk.offer(oid) });
      invalidateEquipment(qc, eid);
    },
  });
}

export function useOfferCompliance(oid: string | null | undefined) {
  return useQuery({
    queryKey: qk.offerCompliance(oid ?? ""),
    queryFn: () => api.get<Run | null>(`/offers/${oid}/compliance`),
    enabled: !!oid,
  });
}

export function useRun(runId: string | null | undefined) {
  return useQuery({
    queryKey: qk.run(runId ?? ""),
    queryFn: () => api.get<Run>(`/compliance-runs/${runId}`),
    enabled: !!runId,
  });
}

function invalidateCompliance(qc: QueryClient, eid: string): void {
  void qc.invalidateQueries({ queryKey: ["compliance-runs"] });
  void qc.invalidateQueries({ queryKey: ["offers"] });
  invalidateEquipment(qc, eid);
}

export function useConfirmResult(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (resId: string) =>
      api.post<ComplianceResult>(`/compliance-results/${resId}/confirm`),
    onSuccess: () => invalidateCompliance(qc, eid),
  });
}

export function useOverrideResult(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { resId: string; classification: Classification; reason: string }) =>
      api.post<ComplianceResult>(`/compliance-results/${args.resId}/override`, {
        classification: args.classification,
        reason: args.reason,
      }),
    onSuccess: () => invalidateCompliance(qc, eid),
  });
}

// ---- Clarifications and deviations ----------------------------------------------------------

export function useClarifications(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.clarifications(eid ?? ""),
    queryFn: () => api.get<Clarification[]>(`/equipment/${eid}/clarifications`),
    enabled: !!eid,
  });
}

export function useUpdateClarification(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { cid: string; status: ClarificationStatus }) =>
      api.patch<ClarificationPatchResult>(`/clarifications/${args.cid}`, { status: args.status }),
    onSuccess: () => invalidateCompliance(qc, eid),
  });
}

export function useDeviations(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.deviations(eid ?? ""),
    queryFn: () => api.get<Deviation[]>(`/equipment/${eid}/deviations`),
    enabled: !!eid,
  });
}

export function useConfirmSeverity(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { did: string; severity: DeviationSeverity; comment?: string }) =>
      api.post<Deviation>(`/deviations/${args.did}/confirm-severity`, {
        severity: args.severity,
        comment: args.comment,
      }),
    onSuccess: () => invalidateCompliance(qc, eid),
  });
}

// ---- TBE ---------------------------------------------------------------------------------------

export function useTbeConfigs(pid: string | null | undefined) {
  return useQuery({
    queryKey: qk.projectTbeConfigs(pid ?? ""),
    queryFn: () => api.get<TbeConfig[]>(`/projects/${pid}/tbe-configurations`),
    enabled: !!pid,
  });
}

type TbeConfigBody = Omit<TbeConfig, "id" | "assumption">;

export function useCreateTbeConfig(pid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: TbeConfigBody) =>
      api.post<TbeConfig>(`/projects/${pid}/tbe-configurations`, body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: qk.projectTbeConfigs(pid) }),
  });
}

export function useUpdateTbeConfig(pid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { cid: string; body: TbeConfigBody }) =>
      api.put<TbeConfig>(`/tbe-configurations/${args.cid}`, args.body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: qk.projectTbeConfigs(pid) }),
  });
}

export function useTbe(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.tbe(eid ?? ""),
    queryFn: () => api.get<Tbe | null>(`/equipment/${eid}/tbe`),
    enabled: !!eid,
  });
}

export function useCreateTbe(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (configuration_id: string) =>
      api.post<Tbe>(`/equipment/${eid}/tbe`, { configuration_id }),
    onSuccess: () => invalidateEquipment(qc, eid),
  });
}

type TbeAction = "recalculate" | "submit" | "approve";

export function useTbeAction(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { tid: string; action: TbeAction }) =>
      api.post<Tbe>(`/tbe-evaluations/${args.tid}/${args.action}`),
    onSuccess: () => invalidateEquipment(qc, eid),
  });
}

export function useUpdateTbe(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: {
      tid: string;
      body: { engineer_comments?: string; technical_summary?: string };
    }) => api.patch<Tbe>(`/tbe-evaluations/${args.tid}`, args.body),
    onSuccess: () => invalidateEquipment(qc, eid),
  });
}
