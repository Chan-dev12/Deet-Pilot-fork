# HTTP API contract (`/api/v1`)

This is the contract between the FastAPI backend and the React frontend. Live OpenAPI is at `http://localhost:8000/docs`.

## Conventions

- **Session.** JSON over HTTP, same origin. The Vite dev server proxies `/api` to `:8000`. The session cookie
  `dsp_session` is HttpOnly and SameSite=Strict, so the frontend sends `credentials: "include"`.
- **Errors.** Errors are RFC 9457 `application/problem+json`: `{type, title, status, detail, errors?}`.
  - `401`: not logged in.
  - `403`: role not allowed.
  - `404`: not found.
  - `409`: state conflict, e.g. approving a draft that is not in review.
  - `422`: validation; `errors` is `[{loc, msg}]`.
  - Gate failures return `409` with `blockers`.
- **Formats.**
  - Engineering numbers are **strings** (Decimal), e.g. `"119.921845317"`.
  - Datetimes are ISO 8601 UTC.
  - IDs are UUID strings.
- **Roles.**
  - `viewer` reads only.
  - `engineer` can upload, extract, review/correct, run compliance, override, confirm, configure the TBE,
    submit, and issue.
  - `approver` can do everything an engineer can, plus approve an MDS or TBE. An approver cannot approve
    something they submitted.
  - `admin` can do everything, plus Settings.
- **Classifications** (`compliant | deviating | unclear | missing`) and other enums are lowercase strings.
  The UI shows the label and an icon.

### Core shapes

```ts
User        { id, username, display_name, role: "viewer"|"engineer"|"approver"|"admin" }
Project     { id, code, name, client, description, settings: { hp_means?: "mechanical"|"electrical"|"metric"|null },
              created_at, equipment_count, document_count }
Equipment   { id, project_id, tag, service, equipment_type, created_at }
Document    { id, project_id, equipment_id, vendor_offer_id, role: "pds"|"project_spec"|"material_spec"|"vendor_offer"|"other",
              filename, media_type, file_kind: "xlsx"|"pdf", sha256, size_bytes, status: "uploaded"|"processing"|"processed"|"failed"|"replaced"|"deleted",
              page_count, scanned_pages: number[], warnings: string[], uploaded_by_name, created_at, latest_job: Job|null,
              removal_reason: string|null }
Job         { id, kind: "extract_document"|"compliance_run", status: "queued"|"running"|"succeeded"|"failed",
              target_type, target_id, error, result, created_at, started_at, finished_at }
SourceRef   { id, document_id, document_name, kind: "excel_cell"|"pdf_table_cell"|"pdf_text_line",
              sheet, cell, page, bbox: [x0,top,x1,bottom]|null, table_index, row_index, col_index, line_index, label, quote }
ExtractedField { id, field_key, display_name, group_key, original_value, original_unit, normalised_value, normalised_unit,
              pressure_basis, text_value, expression_multiplier /* e.g. "1.5" for "1.5 × MAWP" */, normalisation_status, normalisation_note, conversion,
              source_document_id, source_location, source: SourceRef, extraction_method, extraction_method_label,
              confidence, confidence_factors, status, conflict, flags: string[] }
```

`extraction_method_label` values:

| `extraction_method` | Label |
|---|---|
| `excel_cell` | "Excel cell" |
| `pdf_table_cell` | "PDF table cell" |
| `pdf_text_line` | "PDF text line" |
| `llm_structured` | "Local AI (model)" |
| `pattern_fallback` | "Rule-based extraction (no AI)" |
| `rule_derivation` | "Rule derivation" |
| `manual_entry` | "Manual entry" |

## Endpoints

### Auth and system

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/auth/login` | `{username, password}` | `User` (sets the cookie) |
| POST | `/auth/logout` | – | `204` |
| GET | `/auth/me` | – | `User` |
| GET | `/system/status` | – | `{version, database: "sqlite"\|"postgresql", schema_version, schema_label, llm: {mode: "ai"\|"no_ai", available, model, label}}` |
| GET | `/system/config` | – | Read-only configuration: `{schema: {groups, fields, ...}, validation_rules, derivation_rules, compliance_items` (the raw validated YAML documents)`, not_checked_fields: string[], demo_assumptions: [{code, text, where}], tbe_default}` |
| GET | `/users` (admin) | – | `User[]` |

When no model is available, `llm.label` is `"Pattern check (no AI)"`.

### Dashboard and projects

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/dashboard` | – | `{active_projects, equipment_count, documents_processed, pending_approvals: [{revision_id /* MDS revision or TBE id */, equipment_id, equipment_tag, label, project_code, kind: "mds"|"tbe"}], open_deviations, compliance_summary: [{vendor, equipment_tag, offer_id, equipment_id, compliant, deviating, unclear, missing}], recent_activity: AuditEntry[] (10)}` |
| GET | `/projects` | – | `Project[]` |
| POST | `/projects` | `{code, name, client?, description?, settings?}` | `Project` |
| GET | `/projects/{pid}` | – | `Project` |
| PATCH | `/projects/{pid}` | `{name?, client?, description?, settings?}` | `Project` |
| GET | `/projects/{pid}/equipment` | – | `EquipmentSummary[]` |
| POST | `/projects/{pid}/equipment` | `{tag, service?}` | `Equipment` |
| GET | `/equipment/{eid}` | – | `EquipmentSummary` |
| GET | `/equipment/{eid}/workflow` | – | `{stages: [{key, title, state, detail}]}` |

`EquipmentSummary` is `Equipment` plus `{project_code, mds_state, mds_label, document_count, offer_count, tbe_state}`.

`/equipment/{eid}/workflow` returns the five stages: `pds_extraction`, `mds_generation`, `engineer_review`,
`vendor_compliance` and `tbe`. Each `state` is `completed`, `active`, `pending` or `blocked`.

### Documents and extraction

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/projects/{pid}/documents?equipment_id=&role=` | – | `Document[]` |
| POST | `/projects/{pid}/documents` | multipart `file`, `role`, `equipment_id` | `Document`, with the auto-started extraction job in `latest_job` |
| GET | `/documents/{did}` | – | `Document` |
| GET | `/documents/{did}/file` | – | The original file (authenticated stream, `Content-Disposition: inline`) |
| GET | `/documents/{did}/content` | – | `{file_kind, sheets, page_count, scanned_pages, rows: [{text, sheet, page, cells: [{text, location}]}]}` |
| POST | `/documents/{did}/extract` | – | `Job` |
| POST | `/documents/{did}/remove` | `{reason}` | `Document` |
| GET | `/jobs/{jid}` | – | `Job` |
| GET | `/equipment/{eid}/extracted-fields` | – | `ExtractedField[]` |
| GET | `/equipment/{eid}/conflicts` | – | `Conflict[]` |
| POST | `/conflicts/{cid}/resolve` | `{chosen_extracted_field_id, reason}` | `Conflict` |

Uploads are refused with 422 when the file is `.xls`, macro-enabled, encrypted or over 50 MB.

`/documents/{did}/extract` re-runs extraction. It is not allowed for vendor offers.

`/documents/{did}/content` returns the parsed row model, which the review screen grid uses.

`Conflict` is `{id, field_key, display_name, summary, status: "open"|"resolved", candidates: ExtractedField[],
chosen_extracted_field_id, resolved_by_name, resolution_reason}`.

### MDS

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/equipment/{eid}/mds` | – | `{mds_document_id, revisions: RevisionSummary[], current_revision_id}` |
| POST | `/equipment/{eid}/mds/drafts` | – | `Revision` |
| GET | `/mds-revisions/{rid}` | – | `Revision` |
| POST | `/mds-revisions/{rid}/fields/{field_key}` | `FieldAction` | `MdsField` |
| POST | `/mds-revisions/{rid}/validate` | – | `Revision` |
| GET | `/mds-revisions/{rid}/gate` | – | `{ready, blockers: [{code, message, field_key?}]}` |
| POST | `/mds-revisions/{rid}/submit` | `{comment?}` | `Revision` |
| POST | `/mds-revisions/{rid}/approve` | `{content_sha256, comment?}` | `Revision` |
| POST | `/mds-revisions/{rid}/return` | `{reason}` | `Revision` |
| POST | `/mds-revisions/{rid}/discard` | `{reason}` | `Revision` |
| POST | `/mds-revisions/{rid}/issue` | – | `Revision` |
| POST | `/mds-revisions/{rid}/new-draft` | – | `Revision` |
| GET | `/mds-revisions/{rid}/export?format=xlsx\|pdf` | – | File download |
| GET | `/mds-revisions/{rid}/history` | – | `ReviewEntry[]` |

Notes:
- `POST /equipment/{eid}/mds/drafts` builds Draft N from the current extracted fields. It returns 409 if a draft
  or in-review revision already exists.
- `submit` is allowed only from `draft`, and only when the gate is ready (otherwise 409 with blockers).
- `approve` is approver-only, allowed only from `in_review`, and only when the approver is not the submitter.
  `content_sha256` must equal the revision's current hash.
- `return` moves the revision from `in_review` back to `draft`.
- `discard` applies to a draft.
- `issue` (issue for enquiry) applies to approved revisions only.
- `new-draft` creates Draft N+1 copied from the approved revision. When that draft is approved, the old revision
  becomes `superseded`.
- `export` adds the watermark unless the revision is approved and issued.

```ts
RevisionSummary { id, number, label, state, created_at, approved_at, approved_by_name }
Revision  RevisionSummary & { content_sha256, schema_version, template_label, submitted_by_name, submitted_at,
           issued_at, groups: [{key, name, fields: MdsField[]}], validation: RuleResult[], gate: Gate,
           counts: {populated, missing, not_applicable, conflict, attention} }
MdsField  { id, field_key, display_name, group_key, value_type, required, original_value, original_unit,
            normalised_value, normalised_unit, pressure_basis, text_value, precision, display_value,
            status: "populated"|"missing"|"not_applicable"|"conflict", source: SourceRef|null,
            source_extracted_field_id, extraction_method, extraction_method_label, confidence,
            attention_reasons: string[], reviewed, reviewed_by_name, na_reason, manual_reason,
            derivation: {rule_id, proposed_value, proposed_display, precision, explanation, assumption,
                         decision: "pending"|"accepted"|"rejected", decided_by_name}|null,
            demo_assumptions: string[], candidates_count }
FieldAction { action: "mark_reviewed"|"correct"|"mark_na"|"accept_derivation"|"reject_derivation"|"choose_source",
              value?: string, unit?: string, reason?: string, extracted_field_id?: string }
RuleResult { rule_id, severity, outcome, message, expected, actual, approval_status, reference, field_keys }
```

Rules for `FieldAction`:
- `correct` needs `value` and a `reason` of at least 5 characters. It creates a `manual_entry` value that keeps
  the original. A quantity field also needs `unit`.
- `mark_na` needs a `reason`.
- `choose_source` needs `extracted_field_id`.
- Every action requires a draft revision and writes an `engineer_reviews` row and an audit row.

### Vendors, offers and compliance

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/projects/{pid}/vendors` | – | `Vendor[] {id, name}` |
| POST | `/projects/{pid}/vendors` | `{name}` | `Vendor` |
| GET | `/equipment/{eid}/offers` | – | `Offer[]` |
| POST | `/equipment/{eid}/offers` | multipart `vendor_name`, `reference?`, `file` | `Offer` |
| GET | `/offers/{oid}` | – | `Offer & {documents: Document[], extracted_fields: ExtractedField[]}` |
| POST | `/offers/{oid}/compliance-runs` | – | `Job` |
| GET | `/offers/{oid}/compliance` | – | `Run` or `null` |
| GET | `/compliance-runs/{run_id}` | – | `Run` |
| POST | `/compliance-results/{res_id}/confirm` | – | `Result` |
| POST | `/compliance-results/{res_id}/override` | `{classification, reason}` | `Result` |
| GET | `/compliance-runs/{run_id}/export` | – | Compliance matrix xlsx |

Notes:
- `POST /equipment/{eid}/offers` requires an approved MDS revision (409 otherwise). The vendor is created if
  absent, and the offer is pinned to the latest approved revision.
- `POST /offers/{oid}/compliance-runs` extracts the offer, then runs compliance. A new run replaces the current
  one.
- Override reasons must be at least 10 characters.

```ts
Offer  { id, vendor_id, vendor_name, reference, status, mds_revision_id, mds_revision_label, created_at,
         document: Document|null, current_run: RunSummary|null }
RunSummary { id, status, llm_mode, analysis_label, created_at, counts: {compliant, deviating, unclear, missing} }
Run    RunSummary & { vendor_name, offer_id, mds_revision_label, results: Result[], not_checked: {field_key, display_name}[] }
Result { id, item_key, title, order, system_classification, effective_classification, required_display, offered_display,
         explanation, rule_text, evidence: [{quote, document_name, location: {...}, label}], method,
         review_state: "unreviewed"|"confirmed"|"overridden", reviewed_by_name, override_reason,
         checks: [{check_id, field_key, classification, required_display, offered_display, explanation, method, evidence}],
         clarification: {id, text, needed, status}|null, deviation: Deviation|null }
```

### Clarifications and deviations

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/equipment/{eid}/clarifications` | – | `[{id, vendor_name, offer_id, item_key, title, classification, text, needed, status}]` (current runs only) |
| PATCH | `/clarifications/{cid}` | `{status: "draft"\|"issued"\|"closed"}` | Clarification |
| GET | `/equipment/{eid}/deviations` | – | `Deviation[]` |
| POST | `/deviations/{did}/confirm-severity` | `{severity: "minor"\|"major"\|"critical", comment?}` | `Deviation` |
| GET | `/equipment/{eid}/registers/export` | – | xlsx with a clarifications sheet and a deviation-register sheet |

`Deviation` is `{id, number, vendor_name, offer_id, item_key, title, required_display, offered_display, description,
proposed_severity, severity, severity_confirmed, confirmed_by_name, status: "open"|"withdrawn", engineer_comment}`.

### TBE

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/projects/{pid}/tbe-configurations` | – | `TbeConfig[]` |
| POST | `/projects/{pid}/tbe-configurations` | `{name, weights, severity_weights, completeness_credit}` | `TbeConfig` |
| PUT | `/tbe-configurations/{cid}` | same | `TbeConfig` |
| GET | `/equipment/{eid}/tbe` | – | `Tbe` or `null` |
| POST | `/equipment/{eid}/tbe` | `{configuration_id}` | `Tbe` |
| POST | `/tbe-evaluations/{tid}/recalculate` | – | `Tbe` |
| PATCH | `/tbe-evaluations/{tid}` | `{engineer_comments?, technical_summary?}` | `Tbe` |
| POST | `/tbe-evaluations/{tid}/submit` | – | `Tbe` |
| POST | `/tbe-evaluations/{tid}/approve` | – | `Tbe` |
| GET | `/tbe-evaluations/{tid}/export?format=xlsx\|pdf` | – | File download |

Notes:
- New TBE configurations are validated: the weights must sum to 100, otherwise 422.
- `POST /equipment/{eid}/tbe` creates or recalculates the evaluation from each offer's current run.
- `approve` is approver-only, must come from someone other than the submitter, and fails with 409 while provisional.

```ts
TbeConfig { id, name, weights: {technical_compliance, deviation, completeness}, severity_weights: {minor, major, critical},
            completeness_credit: {compliant, deviating, unclear, missing}, assumption }
Tbe { id, state, provisional, provisional_reasons: string[], configuration: TbeConfig, mds_revision_label,
      engineer_comments, technical_summary, submitted_by_name, approved_by_name, approved_at,
      scores: [{vendor_name, offer_id, technical_compliance, deviation_score, completeness, total, evaluable, rank|null,
                explanation: string[], items: {item_key, title, classification, severity}[]}],
      formula_text: string[] }
```

`rank` is `null` while the evaluation is provisional (P13).

### Audit and comments

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/audit?project_id=&entity_type=&entity_id=&limit=50&offset=0` | – | `{total, items: AuditEntry[]}` |
| GET | `/comments?entity_type=&entity_id=` | – | `Comment[]` |
| POST | `/comments` | `{entity_type, entity_id, body}` | `Comment` |

`AuditEntry` is `{id, at, actor_name, action, entity_type, entity_id, project_id, before, after, reason}`.
`Comment` is `{id, body, user_name, created_at}`. Posting a comment needs the engineer role or higher and writes an
audit row (`comment.add`).
