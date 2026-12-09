import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiRequest, apiUpload } from "../client";
import type {
  Conflict,
  Dashboard,
  DocumentItem,
  DocumentRole,
  Equipment,
  EquipmentSummary,
  ExtractedField,
  Job,
  Project,
  ProjectCreate,
  ProjectUpdate,
  SystemConfig,
  SystemStatus,
  User,
  Workflow,
} from "../types";
import { invalidateEquipment, isActiveJob, POLL_MS, qk } from "./keys";

// ---- Auth and system ----------------------------------------------------------

export function useMe() {
  return useQuery({
    queryKey: qk.me,
    queryFn: () => api.get<User>("/auth/me", undefined, { allowUnauthenticated: true }),
    retry: false,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { username: string; password: string }) =>
      apiRequest<User>("/auth/login", { method: "POST", body, allowUnauthenticated: true }),
    onSuccess: (user) => {
      qc.clear();
      qc.setQueryData(qk.me, user);
    },
  });
}

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<null>("/auth/logout"),
    onSettled: () => qc.clear(),
  });
}

export function useSystemStatus() {
  return useQuery({
    queryKey: qk.systemStatus,
    queryFn: () => api.get<SystemStatus>("/system/status"),
    staleTime: 30_000,
  });
}

export function useSystemConfig() {
  return useQuery({
    queryKey: qk.systemConfig,
    queryFn: () => api.get<SystemConfig>("/system/config"),
  });
}

export function useUsers(enabled: boolean) {
  return useQuery({ queryKey: qk.users, queryFn: () => api.get<User[]>("/users"), enabled });
}

// ---- Dashboard and projects ------------------------------------------------------

export function useDashboard() {
  return useQuery({ queryKey: qk.dashboard, queryFn: () => api.get<Dashboard>("/dashboard") });
}

export function useProjects() {
  return useQuery({ queryKey: qk.projects, queryFn: () => api.get<Project[]>("/projects") });
}

export function useProject(pid: string | null | undefined) {
  return useQuery({
    queryKey: qk.project(pid ?? ""),
    queryFn: () => api.get<Project>(`/projects/${pid}`),
    enabled: !!pid,
  });
}

export function useCreateProject() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ProjectCreate) => api.post<Project>("/projects", body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: qk.projects });
      void qc.invalidateQueries({ queryKey: qk.dashboard });
    },
  });
}

export function useUpdateProject(pid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ProjectUpdate) => api.patch<Project>(`/projects/${pid}`, body),
    onSuccess: (project) => {
      qc.setQueryData(qk.project(pid), project);
      void qc.invalidateQueries({ queryKey: qk.projects });
      void qc.invalidateQueries({ queryKey: ["audit"] });
    },
  });
}

export function useProjectEquipment(pid: string | null | undefined) {
  return useQuery({
    queryKey: qk.projectEquipment(pid ?? ""),
    queryFn: () => api.get<EquipmentSummary[]>(`/projects/${pid}/equipment`),
    enabled: !!pid,
  });
}

export function useCreateEquipment(pid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { tag: string; service?: string }) =>
      api.post<Equipment>(`/projects/${pid}/equipment`, body),
    onSuccess: () => invalidateEquipment(qc, null),
  });
}

export function useEquipment(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.equipment(eid ?? ""),
    queryFn: () => api.get<EquipmentSummary>(`/equipment/${eid}`),
    enabled: !!eid,
  });
}

export function useWorkflow(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.workflow(eid ?? ""),
    queryFn: () => api.get<Workflow>(`/equipment/${eid}/workflow`),
    enabled: !!eid,
  });
}

// ---- Documents and extraction ------------------------------------------------------

export function useDocuments(
  pid: string | null | undefined,
  filters: { equipment_id?: string; role?: DocumentRole } = {},
) {
  return useQuery({
    queryKey: qk.projectDocuments(pid ?? "", filters),
    queryFn: () => api.get<DocumentItem[]>(`/projects/${pid}/documents`, filters),
    enabled: !!pid,
  });
}

export function useDocument(did: string | null | undefined) {
  return useQuery({
    queryKey: qk.document(did ?? ""),
    queryFn: () => api.get<DocumentItem>(`/documents/${did}`),
    enabled: !!did,
  });
}

export function useDocumentContent(did: string | null | undefined) {
  return useQuery({
    queryKey: qk.documentContent(did ?? ""),
    queryFn: () => api.get<Record<string, unknown>>(`/documents/${did}/content`),
    enabled: !!did,
  });
}

/** Polls GET /jobs/{id} every 1.5 s while the job is queued or running (documents use this per row). */
export function useJob(jid: string | null | undefined) {
  return useQuery({
    queryKey: qk.job(jid ?? ""),
    queryFn: () => api.get<Job>(`/jobs/${jid}`),
    enabled: !!jid,
    refetchInterval: (query) => (isActiveJob(query.state.data) ? POLL_MS : false),
  });
}

export function useUploadDocument(pid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { file: File; role: DocumentRole; equipment_id: string | null }) =>
      apiUpload<DocumentItem>(`/projects/${pid}/documents`, args.file, {
        role: args.role,
        equipment_id: args.equipment_id,
      }),
    onSuccess: (doc) => {
      void qc.invalidateQueries({ queryKey: qk.projectDocumentsAll(pid) });
      invalidateEquipment(qc, doc.equipment_id);
    },
  });
}

export function useReExtract(pid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (did: string) => api.post<Job>(`/documents/${did}/extract`),
    onSuccess: () => void qc.invalidateQueries({ queryKey: qk.projectDocumentsAll(pid) }),
  });
}

export function useRemoveDocument(pid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { did: string; reason: string }) =>
      api.post<DocumentItem>(`/documents/${args.did}/remove`, { reason: args.reason }),
    onSuccess: (doc) => {
      void qc.invalidateQueries({ queryKey: qk.projectDocumentsAll(pid) });
      invalidateEquipment(qc, doc.equipment_id);
    },
  });
}

export function useExtractedFields(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.extractedFields(eid ?? ""),
    queryFn: () => api.get<ExtractedField[]>(`/equipment/${eid}/extracted-fields`),
    enabled: !!eid,
  });
}

export function useConflicts(eid: string | null | undefined) {
  return useQuery({
    queryKey: qk.conflicts(eid ?? ""),
    queryFn: () => api.get<Conflict[]>(`/equipment/${eid}/conflicts`),
    enabled: !!eid,
  });
}

export function useResolveConflict(eid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (args: { cid: string; chosen_extracted_field_id: string; reason: string }) =>
      api.post<Conflict>(`/conflicts/${args.cid}/resolve`, {
        chosen_extracted_field_id: args.chosen_extracted_field_id,
        reason: args.reason,
      }),
    onSuccess: () => invalidateEquipment(qc, eid),
  });
}
