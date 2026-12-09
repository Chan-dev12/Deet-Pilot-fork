# Frontend feature conventions (DataSheet Pilot)

Read `AGENTS.md` §8 and `docs/architecture/api.md` first. This note explains how the SPA is put together so
new pages stay consistent.

## Layout

```
src/
  main.tsx              QueryClient + RouterProvider
  app/router.tsx        createBrowserRouter; one route per navigation section
  app/AppShell.tsx      sidebar (13 sections, app/nav.ts), top bar (project/equipment selectors,
                        LLM mode chip from /system/status, user + role + logout)
  app/auth.tsx          RequireAuth, useCurrentUser(), usePermissions() {canEdit, canApprove, isAdmin}
  app/context.tsx       SelectionProvider / useSelection(): projectId, equipmentId (URL ?project=&equipment=
                        + localStorage), selectProject(), selectEquipment(), scopedHref(path)
  api/client.ts         fetch wrapper (credentials: include), ApiError (title/detail/errors/blockers),
                        401 -> /login, apiUpload() multipart, downloadFile() blob download, apiUrl()
  api/types.ts          TypeScript transcription of api.md (engineering numbers are strings)
  api/hooks.ts          barrel for api/hooks/*.ts: one TanStack Query hook per endpoint, keys in `qk`
  components/ui/        hand-rolled primitives (import from "@/components/ui")
  components/           PageHeader (with Project › Equipment breadcrumb), QueryState, RequireSelection,
                        WorkflowStages, JsonView
  features/<area>/      pages; each area's index.ts(x) exports its page component(s)
  lib/                  cn(), display formatters (no arithmetic on engineering values)
```

## Data access

- **Never call `fetch` in a component.** Use (or add) a hook in `src/api/hooks/*.ts` and re-export it via
  `src/api/hooks.ts`. Hooks for every endpoint in api.md already exist (MDS, compliance, clarifications,
  deviations, TBE included): `useMds`, `useRevision`, `useGate`, `useFieldAction`, `useRevisionAction`,
  `useOffers`, `useUploadOffer`, `useStartComplianceRun`, `useOfferCompliance`, `useRun`,
  `useConfirmResult`, `useOverrideResult`, `useClarifications`, `useUpdateClarification`, `useDeviations`,
  `useConfirmSeverity`, `useTbeConfigs`, `useCreateTbeConfig`, `useUpdateTbeConfig`, `useTbe`,
  `useCreateTbe`, `useTbeAction`, `useUpdateTbe`, `useComments`, `useAddComment`, `useJob`.
- Query keys come from `qk` in `api/hooks/keys.ts`. Everything about one equipment item lives under
  `["equipment", eid, ...]`, so `invalidateEquipment(qc, eid)` refreshes workflow, summary, fields, MDS,
  offers, clarifications, deviations and TBE together (plus projects, dashboard and audit).
- Long jobs: `useJob(id)` polls `GET /jobs/{id}` every 1.5 s while `queued`/`running`
  (`refetchInterval`). See `features/documents/JobStatus.tsx` for refreshing data when a job finishes;
  reuse the same pattern for compliance runs (`POST /offers/{oid}/compliance-runs` returns a `Job`).
- Downloads (MDS/TBE/matrix/register exports) must use `downloadFile(path, query, fallbackName)`; a plain
  `<a href>` is fine only for viewing an original document in a new tab (`/documents/{id}/file`).
- Errors: show `errorMessage(error)` in an `<Alert tone="bad">`. For gate failures (`409`),
  `error instanceof ApiError` exposes `error.blockers`.

## Pages

- Wrap page content in `<PageHeader title description actions />` (breadcrumb is automatic).
- Use `<RequireSelection>` (project) or `<RequireSelection equipment>` to show guidance until the top bar
  has a selection; the render prop receives `{projectId, equipmentId}`.
- Use `<QueryState query={...}>{(data) => ...}</QueryState>` for loading/error states.
- Empty states explain the next step (`<EmptyState title>Upload a PDS in Document Library.</EmptyState>`).
- Gate buttons on `usePermissions()`: engineer+ (`canEdit`) for edits; approver+ (`canApprove`) for
  approvals. The server is still the authority; render its 403/409 messages.

## Status display

Status is **always icon + text**. Use `<StatusBadge kind value label? />` with one of the vocabularies in
`components/ui/StatusBadge.tsx`: `classification` (compliant/deviating/unclear/missing), `workflow`,
`document`, `job`, `revision`, `review`, `conflict`, `clarification`, `deviation`, `severity`, `tbe`,
`approval` (rule approval_status). Unknown values fall back to a neutral humanised label. Add new
vocabularies there rather than colouring text ad hoc.

## Primitives (`@/components/ui`)

`Button` (variants primary/secondary/ghost/danger, `loading`), `Card`/`CardHeader`/`CardBody`, `Badge`,
`Input`/`Select`/`Textarea`/`Label`/`FormField` (render prop wires id + aria-describedby), `Table`/`THead`/
`TBody`/`TR`/`TH`/`TD`, `Dialog` (portal, focus trap, Escape, focus restore), `ConfirmDialog` (optional
mandatory reason with `reasonMinLength`; `onConfirm` returns a promise, errors stay in the dialog), `Tabs`,
`Alert`, `Spinner`/`PageLoading`, `EmptyState`.

## Honesty rules (P11)

- No mock data, placeholder buttons or invented numbers. If the API lacks a feature, do not render it.
- Show engineering values exactly as the API sends them (strings); never compute, round or convert them.
- Show `extraction_method_label` / `analysis_label` / `llm.label` verbatim (e.g. "Rule-based extraction (no AI)").
- TBE: show "Not ranked" while `rank` is null (provisional, P13), and the "Technical evaluation only — not a
  commercial selection" statement.

## Adding a page

1. Create `src/features/<area>/index.tsx` exporting `<Area>Page`.
2. Add a route in `src/app/router.tsx` and, if it is a navigation section, an entry in `src/app/nav.ts`.
3. Add any missing hook/type in `src/api/` (transcribed from api.md).
4. `npm run build` must pass with zero TypeScript errors.

Workflow pages (A5b):

- `mds/`: revisions, create draft, new draft from approved, discard, issue for enquiry, xlsx/pdf exports.
- `review/`: Engineer Review split view. Left: `SourceViewer` (xlsx -> `SheetGrid` built from
  `/documents/{did}/content`, source cell highlighted; pdf -> `PdfSource` iframe at the page + locator and
  quote). Right: `FieldList`/`FieldRow` grouped by MDS group with Correct / Mark N/A / Choose source /
  derivation Accept-Reject. `GatePanel` (blockers, submit, approve with `content_sha256`, return),
  `ValidationPanel`, `HistoryPanel`. Accepts `?revision=<id>` (dashboard "pending approvals" links use it).
- `compliance/`: offer upload (needs an approved MDS), run compliance (job polling), matrix with
  confirm / override, "Not checked" list, matrix export, cross-vendor comparison.
- `clarifications/`, `deviations/`: registers with status change / severity confirmation and the
  registers export (`components/common/RegistersExport`).
- `tbe/`: evaluation (provisional banner, "Not ranked" while provisional, explanations, formula, text,
  submit / approve) and the DA-010 configuration editor with live validation (`configValidation.ts`
  mirrors the server's rules for feedback only; the server validates and scores).
