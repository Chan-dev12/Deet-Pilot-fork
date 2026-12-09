<!--
Design input archived from the 2026-12-08 planning workflow. It is an independent design pass written BEFORE the
MVP decisions. It is kept for depth and rationale; it is not a description of what is built.
Where it conflicts with docs/project-management/decision-log.md, THE DECISION LOG WINS.
Known errata: hp golden value: 30 kW = 40.2306627 hp(mech) (not 40.2306621). Postgres 18/uuidv7, hash-chained audit, DB grants and per-project lead_engineer roles are post-MVP (see decision log D3, D18, D19). Group keys follow the decision log (bearings_and_lubrication, driver_and_motor, testing_and_inspection).
-->

# DataSheet Pilot: data model, traceability and accountability design

**Basis.** This design covers centrifugal pumps only. It is based on the full 10-slide deck at `d:\Techgium\09368.pptx.pdf` and on the build brief.

**Assumptions.** Any value that needs engineering judgement has a code DA-nnn. It is labelled as a demo assumption and can be edited. §12 lists these codes and the questions for the mentor.

**Paths.** File paths are absolute under `d:/Techgium/`. Paths stored inside database rows are relative to the repo on purpose.

---

## 0. Decisions at a glance

| # | Decision | Choice | Why |
|---|---|---|---|
| D1 | Primary keys | `uuid` (UUIDv7) for every entity. `bigint` identity only for `audit_logs` | IDs in URLs can't be guessed, can be made before the DB insert, and sort by time. The audit log needs a strict sequence |
| D2 | Where UUIDs come from | In the app: `uuid_utils.compat.uuid7()` (Python 3.12 has no `uuid.uuid7`). DB default `uuidv7()` as a fallback | IDs exist before the insert. Raw SQL seed scripts still work |
| D3 | Database | PostgreSQL 18 (`postgres:18`). Mount the volume at `/var/lib/postgresql`, because the PG18 image moved its data directory | Has `uuidv7()` built in, plus `NULLS NOT DISTINCT` and stored generated columns |
| D4 | Engineering numbers | `NUMERIC` with no fixed precision in the DB, `Decimal` in Python, JSON strings in the API | Values stay exact. No float rounding. The browser never does arithmetic |
| D5 | Enums | `text` plus a named `CHECK`, mirrored by a Python `StrEnum` | Migrations are easy, with no `ALTER TYPE` |
| D6 | Provenance | One shared `source_references` table, plus a `source_reference_inputs` table that links derived values to their inputs | Every value has one NOT NULL "where it came from" link, including engineer entries and rule outputs |
| D7 | PDS values vs vendor values | Separate tables that share one SQLAlchemy mixin | A vendor value can never end up in an MDS |
| D8 | Immutability | Triggers plus grants. The app's DB role can't DELETE anything except sessions | Still holds if the app code has a bug |
| D9 | Audit | Append-only. Each row includes a SHA-256 hash of the previous row. Written in the same transaction as the change | Tampering is detectable. The log always matches the data |
| D10 | Approval evidence | A content hash is stored on the revision and on the approval. The client must send back the hash it displayed | The approver signs exactly what they saw |
| D11 | Concurrency | Optimistic locking with `row_version`, plus `FOR UPDATE` row locks during state changes | Two engineers can't silently overwrite each other |
| D12 | Slow work | Parsing and LLM calls run outside DB transactions. Results are saved in one short transaction | No transaction stays open during a model call |
| D13 | Job queue | `extraction_jobs` rows, claimed with `FOR UPDATE SKIP LOCKED` | No Redis or Celery needed |
| D14 | File storage | Files stored by content hash under `DSP_DATA_DIR`, served only through an endpoint that checks permissions | No public URLs. Duplicate files stored once |
| D15 | Auth | Local accounts, argon2id passwords, a session cookie backed by the DB, and password re-entry for approvals | Minimal and revocable, and every approval is tied to a person |
| D16 | Field schema | YAML in the repo, validated by Pydantic, then copied into `field_schemas` / `field_definitions`. Frozen versions are locked by hash | Versioned and reviewable in Git |
| D17 | What the LLM returns | Each field-group JSON schema returns verbatim strings only (value, unit, quote, location hint), never numbers | All arithmetic and comparison is deterministic Python |
| D18 | Derived state | Workflow stage, revision labels, staleness and dashboard counts are SQL views | They can't drift from the underlying data |

---

## 1. Conventions

- **Constraint naming.** `d:/Techgium/backend/app/db/base.py` sets SQLAlchemy's `MetaData(naming_convention=…)` with `ix_`, `uq_`, `ck_`, `fk_` and `pk_` prefixes. This keeps the names Alembic generates stable.
- **Shorthand used in §2:**
  - `std` means `id uuid PK DEFAULT uuidv7(), created_at timestamptz NOT NULL DEFAULT now(), created_by uuid → users`. `created_by` is NULL only for rows written by the system or a worker.
  - `mut` means `updated_at, updated_by → users, row_version int NOT NULL DEFAULT 1`. `row_version` is SQLAlchemy's `version_id_col`; a mismatch returns HTTP 409.
  - `→ t` means `REFERENCES t(id)`.
  - `dsp_reason` is a domain: `text CHECK (VALUE IS NULL OR length(btrim(VALUE)) >= 10)`. Tables that require a reason add `IS NOT NULL`, because a CHECK on NULL passes.
- **Time.** All timestamps are `timestamptz` in UTC. Append-only rows use `clock_timestamp()`, which records the real event time rather than the transaction start.
- **Decimal policy:**
  - Originals are parsed with `Decimal(str)` and stored exactly.
  - Conversions use Pint `UnitRegistry(non_int_type=Decimal)`. This is needed for offset units such as °C and °F (Pint issue #1380). Pint defines the °F offset as `233.15 + 200/9`.
  - Normalised results are rounded to 12 significant digits (`ROUND_HALF_EVEN`).
  - Display rounding is set per field (`ROUND_HALF_UP`). Percentages in explanations use 2 decimal places.
  - Comparisons always use stored values, never display strings.
- **DB roles.** `dsp_owner` owns the schema and runs Alembic. `dsp_app` is used at runtime. Both are created by `d:/Techgium/infra/postgres/init/01-roles.sql`.
- **Generated columns** are declared `STORED` explicitly. PG18 defaults to VIRTUAL, which can't be indexed.
- **Deletion** is always soft, never physical.

---

## 2. Relational schema

### 2.1 Brief entities mapped to tables

| Entity in the brief | Table(s) |
|---|---|
| users | `users`, `user_sessions`, `project_members` |
| projects / equipment | `projects` / `equipment` |
| documents | `documents`, `document_artifacts` |
| document extraction jobs | `extraction_jobs`, `model_invocations` |
| extracted fields | `extracted_fields`, `field_conflicts` |
| source references | `source_references`, `source_reference_inputs` |
| engineering rules | `engineering_rules` (config tables: `field_schemas`, `field_definitions`, `mds_templates`) |
| validation results | `validation_runs`, `validation_results` |
| MDS documents / revisions / field values | `mds_documents`, `mds_revisions`, `mds_field_values`, `mds_field_value_sources` |
| engineer reviews / approvals | `engineer_reviews` / `approvals` |
| vendors / offers / vendor extracted fields | `vendors`, `vendor_offers`, `vendor_extracted_fields` |
| compliance results | `compliance_runs`, `compliance_results`, `compliance_checks`, `compliance_overrides` |
| clarification questions / deviation records | `clarification_questions` / `deviation_records` |
| TBE configurations / scores | `tbe_configurations`, `tbe_criteria`, `tbe_evaluations`, `tbe_scores`, `tbe_score_inputs`, `tbe_score_overrides` |
| audit logs | `audit_logs` (`comments` and `exports` are also tracked artefacts) |

### 2.2 ER diagram

```mermaid
erDiagram
  users ||--o{ user_sessions : "has"
  users ||--o{ project_members : "member"
  projects ||--o{ project_members : "has"
  field_schemas ||--o{ field_definitions : "defines"
  field_schemas ||--o{ projects : "pinned by"
  projects ||--o{ equipment : "contains"
  projects ||--o{ documents : "owns"
  equipment |o--o{ documents : "tagged"
  documents |o--o| documents : "replaces"
  documents ||--o{ document_artifacts : "derives"
  documents ||--o{ extraction_jobs : "processed by"
  extraction_jobs ||--o{ model_invocations : "logs"
  extraction_jobs ||--o{ extracted_fields : "produces"
  documents |o--o{ source_references : "located in"
  engineering_rules |o--o{ source_references : "derivation"
  source_references ||--o{ source_reference_inputs : "derived from"
  source_references ||--o{ extracted_fields : "cites"
  field_conflicts |o--o{ extracted_fields : "groups"
  equipment ||--o| mds_documents : "has"
  mds_templates ||--o{ mds_documents : "formats"
  mds_documents ||--o{ mds_revisions : "versions"
  mds_revisions ||--o{ mds_field_values : "contains"
  mds_field_values ||--o{ mds_field_value_sources : "traced by"
  source_references ||--o{ mds_field_value_sources : "evidence"
  mds_field_values ||--o{ engineer_reviews : "history"
  mds_revisions ||--o{ approvals : "signed"
  mds_revisions |o--o{ validation_runs : "validated"
  validation_runs ||--o{ validation_results : "contains"
  engineering_rules ||--o{ validation_results : "evaluated"
  vendors ||--o{ vendor_offers : "submits"
  mds_revisions ||--o{ vendor_offers : "enquiry baseline"
  vendor_offers |o--o{ documents : "comprises"
  vendor_offers ||--o{ vendor_extracted_fields : "yields"
  vendor_offers ||--o{ compliance_runs : "checked in"
  mds_revisions ||--o{ compliance_runs : "pinned to"
  compliance_runs ||--o{ compliance_results : "produces"
  mds_field_values ||--o{ compliance_results : "requirement"
  vendor_extracted_fields |o--o{ compliance_results : "offered"
  compliance_results ||--|{ compliance_checks : "method detail"
  compliance_results ||--o{ compliance_overrides : "overridden"
  compliance_results ||--o| deviation_records : "raises"
  compliance_results ||--o| clarification_questions : "prompts"
  projects ||--o{ tbe_configurations : "configures"
  tbe_configurations ||--|{ tbe_criteria : "weights"
  tbe_configurations ||--o{ tbe_evaluations : "used by"
  mds_revisions ||--o{ tbe_evaluations : "baseline"
  tbe_evaluations ||--o{ tbe_scores : "contains"
  tbe_scores ||--o{ tbe_score_inputs : "explained by"
  compliance_results ||--o{ tbe_score_inputs : "feeds"
  tbe_scores ||--o{ tbe_score_overrides : "overridden"
  users ||--o{ audit_logs : "acts"
```

### 2.3 Tables

```sql
-- A. Identity & access
users(std, mut, username text NOT NULL /*uq lower()*/, display_name text NOT NULL, email text,
  password_hash text NOT NULL /*argon2id; never in API/audit*/, system_role text CHECK IN ('admin','user'),
  is_active bool DEFAULT true, must_change_password bool DEFAULT true, failed_login_count int DEFAULT 0,
  locked_until timestamptz, last_login_at timestamptz)
user_sessions(std, user_id → users NOT NULL, token_sha256 bytea UNIQUE NOT NULL, expires_at, last_seen_at,
  revoked_at, client_ip inet, user_agent text)                         -- the only table the app may DELETE from
project_members(project_id → projects, user_id → users, project_role text CHECK IN ('viewer','engineer','lead_engineer'),
  is_active bool DEFAULT true, created_at, created_by, mut, PK(project_id,user_id))

-- B. Projects & equipment
projects(std, mut, name text NOT NULL, reference_number text NOT NULL /*uq lower()*/,
  equipment_category text DEFAULT 'centrifugal_pump' CHECK (= 'centrifugal_pump'),
  field_schema_id → field_schemas NOT NULL /*pinned*/, settings jsonb NOT NULL DEFAULT '{}' /*ProjectSettings*/,
  status text CHECK IN ('active','archived'), description text)
equipment(std, mut, project_id → projects NOT NULL, tag text NOT NULL, tag_normalised text NOT NULL /*NFKC, upper, unicode dashes→'-'*/,
  service text, equipment_category text CHECK (= 'centrifugal_pump'), status text CHECK IN ('active','deleted'),
  deleted_by, deleted_at, delete_reason dsp_reason, CHECK (status<>'deleted' OR delete_reason IS NOT NULL))
  -- UNIQUE (project_id, tag_normalised) WHERE status='active'
```

`ProjectSettings` is validated by Pydantic, and every change is audited.

- `unit_policy`:
  - `gpm_means`: `US` | `UK` | `null`
  - `hp_means`: `mechanical` | `electrical` | `metric` | `null`
  - `unstated_pressure_basis`: `gauge` | `absolute` | `null`
  - `null` (the default) means the unit is ambiguous and is not converted.
- `display_units`, for example pressure_gauge = "bar g".
- `review_confidence_threshold`: 0.850 (DA-008).
- `conflict_compare`: `display_precision` (DA-009).
- `require_independent_approver`: true.
- `approved_materials`: a list per field of `{value, source_document_id, location}`.

```sql
-- C. Configuration
field_schemas(std, schema_key text, version text /*semver*/, status text CHECK IN ('draft','frozen','retired'),
  source_path text, source_sha256 bytea, definition jsonb NOT NULL, frozen_by, frozen_at, UNIQUE(schema_key,version))
field_definitions(field_schema_id → field_schemas, field_key text, group_key text, display_name text,
  data_type text CHECK IN ('quantity','integer','enum','designation','text','boolean','expression'),
  quantity_kind text, canonical_unit text, expected_pressure_basis text CHECK IN ('gauge','absolute','differential'),
  requirement_level text CHECK IN ('required','recommended','optional'), party text CHECK IN ('purchaser','vendor','both'),
  compliance_method text CHECK IN ('numeric_min','numeric_max','numeric_range','exact','enum_match','text_clause',
     'presence','rule_expression','info_only'), display_precision smallint, sort_order int, PK(field_schema_id, field_key))
engineering_rules(std, rule_code text /*'VAL-DP-001'*/, version int, scope text CHECK IN ('validation','derivation','compliance'),
  name text, description text, logic_type text /*registered Python function key; no eval*/, field_keys text[],
  parameters jsonb, severity text CHECK IN ('error','warning','info'),
  approval_status text CHECK IN ('system_check','proposed','demo_assumption','mentor_approved','retired'),
  approval_reference text, approved_by, approved_at, field_schema_id → field_schemas, source_path, source_sha256,
  UNIQUE(rule_code,version), CHECK (approval_status<>'mentor_approved' OR approval_reference IS NOT NULL))
  -- only system_check / demo_assumption / mentor_approved rules execute; 'proposed' reported as "awaiting mentor approval"
mds_templates(std, project_id → projects /*NULL = global*/, name, version, kind text CHECK IN ('uploaded_approved','builtin_demo'),
  document_id → documents, field_schema_id → field_schemas, cell_mapping jsonb /*field_key→{sheet,value_cell,unit_cell,source_cell}*/,
  display_label text /*builtin: 'DEMONSTRATION TEMPLATE - not an industry-approved standard'*/,
  approval_status text CHECK IN ('pending','approved','demo_only'), approved_by, approved_at, approval_reference,
  CHECK ((kind='builtin_demo') = (document_id IS NULL)))

-- D. Documents & extraction
documents(std, mut, project_id → projects NOT NULL, equipment_id → equipment /*NULL = project-wide*/,
  vendor_offer_id → vendor_offers, document_type text CHECK IN ('pds','project_specification','client_requirement',
    'material_specification','mds_template','vendor_offer','vendor_datasheet','performance_curve','drawing',
    'clarification_response','other'),
  data_classification text NOT NULL CHECK IN ('synthetic','sanitised','mentor_approved'),
  title text, original_filename text /*display only*/, file_format text CHECK IN ('xlsx','xls','pdf'),
  detected_mime text /*from magic bytes*/, size_bytes bigint CHECK (>0), sha256 bytea CHECK (octet_length=32),
  storage_key text /*'blobs/sha256/ab/cd/<hex>'*/, pdf_page_count int, pdf_text_layer text CHECK IN ('text','scanned','mixed'),
  excel_sheet_names text[], status text CHECK IN ('active','replaced','deleted'), replaces_document_id → documents UNIQUE,
  status_reason dsp_reason, status_changed_by, status_changed_at,
  CHECK (status='active' OR status_reason IS NOT NULL))
  -- UNIQUE (project_id, sha256) WHERE status='active'
document_artifacts(std, document_id → documents, kind text CHECK IN ('docling_json','pdf_words','page_image','ocr_words','sheet_grid'),
  page_number int, sheet_name text, producer text, producer_version text, storage_key text, sha256 bytea,
  UNIQUE NULLS NOT DISTINCT (document_id, kind, page_number, sheet_name, producer_version))
extraction_jobs(std, project_id, document_id → documents, equipment_id, vendor_offer_id,
  job_kind text CHECK IN ('pds_extraction','vendor_offer_extraction'), pipeline text CHECK IN ('excel','pdf_text','pdf_ocr'),
  adapter_kind text CHECK IN ('deterministic_only','ollama','local_openai_compatible','demo_rules'), model_name, model_digest,
  field_schema_id, parser_versions jsonb /*docling, pdfplumber, openpyxl, xlrd, pint*/,
  status text CHECK IN ('queued','running','succeeded','partially_succeeded','failed','cancelled'),
  attempts int, lease_expires_at, worker_id, queued_at, started_at, finished_at, error_code, error_message, stats jsonb)
model_invocations(id, created_at clock_timestamp(), purpose text CHECK IN ('field_group_extraction','text_clause_check','clarification_draft'),
  adapter_kind text CHECK IN ('ollama','local_openai_compatible','demo_rules'),
  is_ai bool GENERATED ALWAYS AS (adapter_kind<>'demo_rules') STORED, model_name, model_digest, params jsonb /*temperature 0, seed*/,
  json_schema_name text /*'group.hydraulic_performance@1.0.0'*/, json_schema_sha256, prompt_template_key, prompt_sha256,
  prompt_text text, response_text, response_json jsonb, schema_valid bool, duration_ms, error,
  extraction_job_id → extraction_jobs, compliance_run_id → compliance_runs)          -- append-only

-- E. Provenance & extracted evidence
source_references(id, created_at clock_timestamp(), project_id → projects,
  kind text CHECK IN ('excel_cell','excel_range','pdf_text_span','pdf_table_cell','pdf_ocr_region',
                      'manual_entry','rule_derivation','template_default','demo_assumption'),
  document_id → documents,
  sheet_name, sheet_index int, cell_ref /*'C14'*/, merged_range /*'C14:E14'*/, label_cell_ref, label_text, unit_cell_ref, unit_text,
  cell_number_format, cell_formula, cell_value_cached bool,
  page_number int, page_width_pt numeric, page_height_pt numeric, bbox_x0, bbox_top, bbox_x1, bbox_bottom numeric /*pt, top-left origin*/,
  table_index int, row_index int, col_index int /*1-based grid incl. header rows*/, section_path text[],
  char_start int, char_end int, text_extractor text /*offsets valid only for this extractor+version*/,
  ocr_engine, ocr_engine_version, ocr_confidence numeric(4,3), ocr_dpi int, page_artifact_id → document_artifacts,
  quoted_text text, entered_by → users, reason dsp_reason, rule_id → engineering_rules, derivation_formula text,
  derivation_inputs jsonb, assumption_code text /*'DA-003'*/, display_ref text NOT NULL /*'PDS_P-101.xlsx › Sheet1!C14'*/,
  -- per-kind CHECKs:
  --   excel_* needs document, sheet, cell; excel_range needs merged_range;
  --   pdf_* needs document, page, bbox; pdf_table_cell needs table/row/col;
  --   pdf_ocr_region needs engine, confidence, page_artifact;
  --   manual_entry needs entered_by + reason; rule_derivation needs rule + formula + inputs;
  --   template_default needs document + cell; demo_assumption needs code + reason
  )                                                                                  -- append-only
source_reference_inputs(source_reference_id → source_references, input_source_reference_id → source_references,
  input_role text /*'left_operand'|'cited_evidence'|'corrected_from'*/, PK(both), CHECK (ids differ))   -- append-only DAG
field_conflicts(std, mut, project_id, equipment_id → equipment NOT NULL, field_schema_id, field_key,
  conflict_kind text CHECK IN ('multiple_values_same_document','cross_document_mismatch','not_comparable'),
  status text CHECK IN ('open','resolved','superseded'), detected_by_job_id → extraction_jobs,
  resolution_kind text CHECK IN ('selected_candidate','manual_value','not_applicable'), resolved_extracted_field_id → extracted_fields,
  resolution_reason dsp_reason, resolved_by, resolved_at, CHECK (status<>'resolved' OR (resolution_kind, reason, resolved_by NOT NULL)))
  -- UNIQUE (equipment_id, field_key) WHERE status='open'

-- ExtractedValueMixin: shared by extracted_fields and vendor_extracted_fields
--   field_schema_id, field_key (FK → field_definitions), display_name;
--   original_text NOT NULL ('528'), original_value_numeric numeric, original_unit ('USgpm'), original_unit_resolved;
--   pressure_basis CHECK IN ('gauge','absolute','differential','unknown');
--   value_text ('53B','IP55'), value_bool, value_json (expressions);
--   normalised_value numeric (12 s.f.), normalised_unit;
--   conversion_status CHECK IN ('not_required','converted','ambiguous_unit','ambiguous_basis','basis_mismatch',
--       'incompatible_dimension','unrecognised_unit','unit_missing','value_unparseable');
--   conversion_method ('pint(Decimal) USgpm->m**3/h x0.22712470704');
--   extraction_method CHECK IN ('excel_cell','excel_table','pdf_text','pdf_table','pdf_ocr','llm_structured','demo_adapter');
--   model_invocation_id; source_reference_id NOT NULL;
--   confidence numeric(4,3) NOT NULL CHECK 0..1, confidence_basis jsonb NOT NULL, issue_codes text[];
--   status CHECK IN ('pending_review','accepted','rejected','superseded'), status_reason dsp_reason, status_changed_by/at
extracted_fields(std, <mixin>, extraction_job_id NOT NULL, document_id NOT NULL, project_id, equipment_id /*NULL=project-wide*/,
  conflict_id → field_conflicts, has_conflict bool GENERATED ALWAYS AS (conflict_id IS NOT NULL) STORED)

-- F. Validation
validation_runs(std, project_id, equipment_id, mds_revision_id → mds_revisions /*NULL = post-extraction*/,
  trigger text CHECK IN ('post_extraction','mds_generation','manual','pre_submit','pre_approval'),
  rule_set_snapshot jsonb /*[{code,version,approval_status}]*/, summary jsonb, finished_at)          -- append-only
validation_results(std, validation_run_id → validation_runs, rule_id → engineering_rules /*exact version*/,
  issue_type text CHECK IN ('missing_required','multiple_values','cross_document_conflict','invalid_unit','unrecognised_unit',
    'ambiguous_unit','pressure_basis_mismatch','incompatible_dimension','low_confidence','ocr_derived','unsupported_value',
    'formula_without_cached_value','rule_check','demo_assumption_present'),
  outcome text CHECK IN ('pass','fail','not_evaluated'), severity text, field_key, mds_field_value_id, extracted_field_id,
  field_conflict_id, expected text, actual text, explanation text NOT NULL, source_reference_id,
  rule_reference text /*'VAL-DP-001 v1 - DEMO ASSUMPTION DA-015'*/, acknowledged_by, acknowledged_at,
  acknowledgement_reason dsp_reason, CHECK ((acknowledged_by IS NULL) = (acknowledgement_reason IS NULL)))

-- G. MDS, review, approval
mds_documents(std, project_id, equipment_id → equipment UNIQUE /*one MDS per tag*/, mds_template_id, field_schema_id, document_number)
mds_revisions(std, mut, mds_document_id → mds_documents, draft_number int NOT NULL, revision_number int /*set at approval*/,
  status text CHECK IN ('draft','in_review','approved','superseded','discarded'), parent_revision_id → mds_revisions,
  generation_method text CHECK IN ('generated','regenerated','new_draft_from_approved'), mds_template_id, field_schema_id,
  rule_set_snapshot jsonb, input_document_ids uuid[], submitted_by, submitted_at, approved_by, approved_at,
  content_sha256 bytea, superseded_by_revision_id → mds_revisions, superseded_at, discarded_reason dsp_reason,
  released_by, released_at /*explicit issue for enquiry*/,
  UNIQUE(mds_document_id,draft_number), UNIQUE(mds_document_id,revision_number),
  CHECK ((status IN ('approved','superseded')) = (revision_number, approved_by, approved_at, content_sha256 all NOT NULL)),
  CHECK ((status='superseded') = (superseded_by_revision_id IS NOT NULL)),
  CHECK (released_at IS NULL OR status IN ('approved','superseded')))
  -- UNIQUE (mds_document_id) WHERE status IN ('draft','in_review');  UNIQUE (mds_document_id) WHERE status='approved'
mds_field_values(std, mut, mds_revision_id → mds_revisions, field_schema_id, field_key, group_key,
  population_status text CHECK IN ('populated','not_available','not_applicable','unresolved_conflict','unclear'),
  value_origin text CHECK IN ('extracted','rule_derived','manual_entry','template_default','demo_assumption'),
  value_numeric numeric, value_unit text, pressure_basis text, value_text, value_bool, value_json,     -- authoritative MDS value
  original_text, original_value_numeric, original_unit, normalised_value_unrounded numeric, conversion_method,
  mds_rounding jsonb /*{"decimals":0,"mode":"ROUND_HALF_UP","assumption":"DA-001"}*/,
  primary_extracted_field_id → extracted_fields, primary_source_reference_id → source_references,
  confidence numeric(4,3) /*NULL for engineer/rule values*/,
  review_status text CHECK IN ('unreviewed','verified','corrected','accepted','rejected'),
  requires_attention bool, attention_reasons text[], not_applicable_reason dsp_reason, is_demo_assumption bool,
  compliance_check_enabled bool NOT NULL /*vendor-check scope, frozen at approval*/, carried_forward_from_id → mds_field_values,
  UNIQUE(mds_revision_id, field_key), UNIQUE(mds_revision_id, id) /*composite FK target*/,
  CHECK (population_status<>'populated' OR (primary_source_reference_id IS NOT NULL AND value_origin IS NOT NULL)),  -- traceability by construction
  CHECK (population_status<>'not_applicable' OR not_applicable_reason IS NOT NULL),
  CHECK (value_origin IS DISTINCT FROM 'demo_assumption' OR is_demo_assumption))
mds_field_value_sources(mds_revision_id, mds_field_value_id, source_reference_id → source_references, extracted_field_id,
  role text CHECK IN ('primary','supporting','rejected_alternative','previous_primary'), created_at, created_by,
  PK(mds_field_value_id, source_reference_id), FK (mds_revision_id, mds_field_value_id) → mds_field_values(mds_revision_id, id))
engineer_reviews(id, created_at clock_timestamp(), mds_revision_id, mds_field_value_id /*composite FK as above*/,
  action text CHECK IN ('verify','correct_value','change_unit','enter_manual_value','mark_not_applicable','accept_proposed',
    'reject_proposed','resolve_conflict','set_compliance_scope','revert','carry_forward'),
  previous_state jsonb, new_state jsonb /*value, unit, basis, statuses, primary source*/, reason dsp_reason,
  resulting_source_reference_id, field_conflict_id, validation_result_id, actor_id → users, actor_display text NOT NULL,
  CHECK (action IN ('verify','accept_proposed','carry_forward') OR reason IS NOT NULL),
  CHECK (action='carry_forward' OR actor_id IS NOT NULL))                            -- append-only
approvals(id, created_at clock_timestamp(),
  approval_type text CHECK IN ('mds_revision','mds_release','mds_template','engineering_rule','clarification',
    'deviation_disposition','tbe_configuration','tbe_evaluation'),
  decision text CHECK IN ('approved','returned','rejected'),
  mds_revision_id, mds_template_id, engineering_rule_id, clarification_question_id, deviation_record_id,
  tbe_configuration_id, tbe_evaluation_id,
  approver_id → users NOT NULL /*no system user exists*/, approver_display text, approver_project_role text,
  statement text NOT NULL, comment dsp_reason, content_sha256 bytea, reauthenticated bool NOT NULL,
  independent_of_submitter bool NOT NULL,
  CHECK (num_nonnulls(<the 7 target ids>) = 1), CHECK (decision='approved' OR comment IS NOT NULL))  -- append-only

-- H. Vendors & compliance
vendors(std, mut, name, name_normalised UNIQUE, short_code text UNIQUE CHECK (~ '^[A-Z0-9]{2,6}$') /*'VA'*/, notes)
vendor_offers(std, mut, project_id, equipment_id, vendor_id → vendors,
  enquiry_mds_revision_id → mds_revisions NOT NULL /*trigger: approved*/, offer_reference, offer_revision, received_on date,
  status text CHECK IN ('received','extracting','extracted','evaluated','withdrawn'),
  UNIQUE(equipment_id, vendor_id, offer_reference, offer_revision))
vendor_extracted_fields(std, <mixin>, extraction_job_id, document_id, vendor_offer_id NOT NULL, vendor_id NOT NULL,
  quoted_text text NOT NULL /*vendor's own words*/, from_graphic bool DEFAULT false /*curve/drawing key value*/)
compliance_runs(std, vendor_offer_id, mds_revision_id NOT NULL /*trigger: approved*/, field_schema_id, rule_set_snapshot,
  text_adapter_kind text CHECK IN ('ollama','local_openai_compatible','demo_rules','none'), model_name, model_digest,
  status text CHECK IN ('running','completed','failed','superseded'), started_at, finished_at, summary jsonb,
  UNIQUE(id, mds_revision_id))
  -- UNIQUE (vendor_offer_id) WHERE status='completed'
compliance_results(std, mut, compliance_run_id, mds_revision_id, mds_field_value_id, vendor_offer_id, field_key,
  vendor_extracted_field_id, check_method text CHECK IN ('numeric_min','numeric_max','numeric_range','exact','enum_match',
    'text_clause','presence','rule_expression'),
  system_classification text CHECK IN ('compliant','deviating','unclear','missing'),
  effective_classification text CHECK IN (same 4),
  requirement_display text, offered_display text, explanation text NOT NULL, calc_details jsonb NOT NULL,
  evidence_source_reference_id → source_references, search_scope jsonb NOT NULL /*what was searched for a MISSING*/,
  has_method_disagreement bool, check_error bool,
  UNIQUE(compliance_run_id, field_key),
  FK (compliance_run_id, mds_revision_id) → compliance_runs(id, mds_revision_id),
  FK (mds_revision_id, mds_field_value_id) → mds_field_values(mds_revision_id, id),        -- result pinned to its run's revision
  CHECK (system_classification='missing' OR evidence_source_reference_id IS NOT NULL))
compliance_checks(id, created_at, compliance_result_id, method text CHECK IN ('deterministic_numeric','deterministic_designation',
  'presence','llm_text_clause','demo_text_clause'), outcome text CHECK IN ('compliant','deviating','unclear','missing','error'),
  is_decisive bool, inputs jsonb, output jsonb, explanation text, vendor_quote text, quote_verified bool,
  model_invocation_id, rule_id)   -- append-only; UNIQUE (compliance_result_id) WHERE is_decisive
compliance_overrides(id, created_at, compliance_result_id, previous_classification, new_classification,
  reason dsp_reason NOT NULL, responsible_engineer_id → users NOT NULL, responsible_engineer_display text)   -- append-only

-- I. Clarifications & deviations
clarification_questions(std, mut, code text /*'CLQ-P-101-VA-003'*/, project_id, equipment_id, vendor_offer_id, mds_revision_id,
  compliance_result_id UNIQUE NOT NULL, deviation_record_id, field_key,
  trigger_classification text CHECK IN ('deviating','missing','unclear'),
  generation_method text CHECK IN ('template','llm_draft','manual'), template_key, grounding jsonb NOT NULL,
  generated_text text NOT NULL /*immutable*/, current_text text NOT NULL,
  status text CHECK IN ('draft','approved','rejected','issued','answered','closed'), approved_by, approved_at,
  response_text, response_document_id → documents, closed_by, closed_at, UNIQUE(project_id, code))
deviation_records(std, mut, code text /*'DEV-P-101-VA-001'*/, origin text CHECK IN ('compliance','manual'),
  project_id, equipment_id, vendor_id, vendor_offer_id, mds_revision_id, compliance_result_id UNIQUE, field_key,
  requirement_text, vendor_response_text, classification text CHECK (= 'deviating'),
  proposed_severity text CHECK IN ('minor','major','critical') /*from config, DA-011*/,
  severity text CHECK IN (same) /*engineer-set; NULL = unassessed*/, severity_set_by, severity_set_at, technical_impact text,
  evidence_source_reference_id NOT NULL, resolution_status text CHECK IN ('open','clarification_requested','vendor_to_comply',
    'accepted_by_engineer','rejected','resolved','withdrawn'), resolution_note dsp_reason,
  UNIQUE(project_id, code), CHECK ((origin='compliance') = (compliance_result_id IS NOT NULL)))
  -- engineer comments → comments; approval history → approvals + audit_logs

-- J. TBE
tbe_configurations(std, mut, project_id, version int, name, status text CHECK IN ('draft','active','retired'),
  severity_points jsonb /*{"minor":1,"major":3,"critical":5} DA-012*/, activated_by, activated_at, UNIQUE(project_id, version))
tbe_criteria(std, mut, tbe_configuration_id, criterion_key text CHECK IN ('technical_compliance','deviation_severity','completeness'),
  weight_percent numeric(5,2) CHECK 0..100, formula_key text, parameters jsonb, UNIQUE(tbe_configuration_id, criterion_key))
tbe_evaluations(std, mut, project_id, equipment_id, mds_revision_id /*trigger: approved*/, tbe_configuration_id,
  status text CHECK IN ('draft','calculated','in_review','approved','superseded'), summary text, latest_calculation_seq int,
  is_ranking_available bool, content_sha256, submitted_by/at, approved_by/at)
tbe_scores(std, tbe_evaluation_id, calculation_seq int, vendor_offer_id, compliance_run_id,
  criterion_key text CHECK IN ('technical_compliance','deviation_severity','completeness','overall'),
  weight_percent numeric(5,2), calculated_score numeric(7,3) /*NULL if incomplete*/, weighted_contribution numeric(7,3),
  is_complete bool, incompleteness_reasons text[], explanation text NOT NULL, calc_details jsonb, rank int,
  UNIQUE(tbe_evaluation_id, calculation_seq, vendor_offer_id, criterion_key))         -- append-only
tbe_score_inputs(tbe_score_id, compliance_result_id, deviation_record_id, contribution jsonb, PK(tbe_score_id, compliance_result_id))
tbe_score_overrides(id, created_at, tbe_score_id, previous_score, new_score numeric(7,3) CHECK 0..100,
  reason dsp_reason NOT NULL, engineer_id NOT NULL, engineer_display)                  -- append-only

-- K. Cross-cutting
comments(id, created_at, project_id, author_id NOT NULL, body text NOT NULL,
  extracted_field_id, mds_field_value_id, mds_revision_id, compliance_result_id, deviation_record_id,
  clarification_question_id, vendor_offer_id, tbe_evaluation_id, CHECK (num_nonnulls(<targets>) = 1))   -- append-only
exports(std, project_id, kind text CHECK IN ('mds_xlsx','mds_pdf','validation_report_pdf','compliance_matrix_xlsx','clarifications_xlsx',
  'deviation_register_xlsx','tbe_xlsx','tbe_pdf','audit_csv'), mds_revision_id, tbe_evaluation_id, vendor_offer_id,
  is_draft_watermarked bool /*'DRAFT - NOT FOR VENDOR RELEASE'*/, template_label text, source_content_sha256,
  storage_key, file_sha256, size_bytes)                                                -- append-only
```

Circular foreign keys use `use_alter=True` or are added in a later migration. The cycles are documents ↔ vendor_offers, extracted_fields ↔ field_conflicts, and model_invocations → compliance_runs.

### 2.4 Rules the database enforces

| Trigger function | Tables | What it enforces |
|---|---|---|
| `dsp_forbid_mutation()` (BEFORE UPDATE/DELETE on rows, plus BEFORE TRUNCATE) | audit_logs, approvals, engineer_reviews, source_references, source_reference_inputs, compliance_checks, compliance_overrides, tbe_scores, tbe_score_inputs, tbe_score_overrides, comments, model_invocations, validation_runs, exports, document_artifacts | Append-only |
| `dsp_audit_chain()` (BEFORE INSERT) | audit_logs | Builds the hash chain (§6) |
| `dsp_mds_revision_guard()` | mds_revisions | Only legal state changes. An approved row is frozen except for supersede and release. No delete |
| `dsp_mds_child_guard()` | mds_field_values, mds_field_value_sources | Parent revision must be `draft`. No delete |
| `dsp_evidence_guard()` | extracted_fields, vendor_extracted_fields | Only `status*` and `conflict_id` can change |
| `dsp_documents_guard()` | documents | sha256, storage_key, filename, size and project can't change. Status only goes active → replaced/deleted |
| `dsp_validation_result_guard()` | validation_results | Only acknowledgement columns change, and only while the linked revision is draft or in review |
| `dsp_require_approved_baseline(col)` (BEFORE INSERT; locks the revision `FOR SHARE`) | vendor_offers, compliance_runs, tbe_evaluations | The referenced revision must be `approved` |
| `dsp_compliance_result_guard()` | compliance_results | Only `effective_classification` and `mut` columns change |
| `dsp_tbe_weights_100()` (deferred constraint trigger, checked at commit) | tbe_criteria | Weights in each configuration add up to exactly 100.00. The API also validates this |
| `dsp_tbe_config_guard()` / `dsp_tbe_evaluation_guard()` | TBE tables | Configuration frozen once not `draft`. An approved evaluation is frozen |

```sql
CREATE FUNCTION dsp_mds_revision_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE ok text[] := ARRAY['status','superseded_by_revision_id','superseded_at','released_by','released_at','updated_at','updated_by','row_version'];
BEGIN
  IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'dsp: MDS revisions are never deleted'; END IF;
  IF NOT ((OLD.status, NEW.status) IN (('draft','draft'),('draft','in_review'),('in_review','draft'),('in_review','approved'),
          ('approved','approved'),('approved','superseded'),('draft','discarded'))) THEN
    RAISE EXCEPTION 'dsp: illegal MDS transition % -> %', OLD.status, NEW.status; END IF;
  IF OLD.status = 'approved' AND (to_jsonb(NEW) - ok) IS DISTINCT FROM (to_jsonb(OLD) - ok) THEN
    RAISE EXCEPTION 'dsp: approved MDS revision % is immutable', OLD.id; END IF;
  IF OLD.released_at IS NOT NULL AND NEW.released_at IS DISTINCT FROM OLD.released_at THEN
    RAISE EXCEPTION 'dsp: release record is immutable'; END IF;
  RETURN NEW;
END $$;
```

**Grants** are applied by migration `0003_roles_and_grants` and re-applied by an `apply_grants()` helper in every later migration:

- `dsp_app` gets SELECT, INSERT, UPDATE on the mutable tables.
- It gets only SELECT and INSERT on the append-only tables.
- It gets DELETE only on `user_sessions`.
- PUBLIC gets nothing.

### 2.5 Key indexes

- **Documents and jobs:** `documents(project_id,status,document_type)`; `extraction_jobs(queued_at) WHERE status='queued'`.
- **Extracted values:** `extracted_fields(equipment_id,field_key)`, `(document_id)`, `(conflict_id) WHERE NOT NULL`; `vendor_extracted_fields(vendor_offer_id,field_key)`.
- **Provenance:** `source_references(document_id,kind)`; `source_reference_inputs(input_source_reference_id)`.
- **MDS:** `mds_field_values(mds_revision_id,population_status)`, `(mds_revision_id) WHERE requires_attention`; `engineer_reviews(mds_field_value_id,created_at)`.
- **Compliance and deviations:** `compliance_results(vendor_offer_id,effective_classification)`; `deviation_records(project_id,resolution_status)`.
- **Audit:** `audit_logs(entity_type,entity_id,id DESC)`, `(project_id,id DESC)`, `(actor_user_id,id DESC)`, `(request_id)`.

### 2.6 Derived views (nothing here is stored)

- **`v_mds_revision_labels`.** If `revision_number` is set, the label is `'Revision ' || revision_number::text || ' (Engineer Approved)'`, with " - superseded" appended when superseded. Otherwise it is `'Draft ' || draft_number::text`.
- **`v_compliance_run_staleness`.** `is_stale` is `revision.status <> 'approved'`.
- **`v_equipment_workflow`.** Per tag:

| Stage | Completed | Active | Blocked | Pending |
|---|---|---|---|---|
| PDS Extraction | Latest jobs succeeded for all active input documents | Jobs queued or running | Latest job failed | No PDS uploaded |
| MDS Generation | A non-discarded revision exists | – | Extraction not completed | Extraction done, no revision |
| Engineer Review | An approved revision exists | A draft or in_review revision exists | No revision | – |
| Vendor Compliance | Every non-withdrawn offer has a current, non-stale run | Some offers have no run or a stale run | No approved revision | No offers yet |
| TBE & Bid Outputs | TBE approved | TBE in draft, calculated or in review | Compliance incomplete or deviation severities unassessed | – |

- **`v_dashboard_counts`**, built only from real rows:
  - active projects;
  - equipment under evaluation;
  - documents processed;
  - pending approvals;
  - open deviations;
  - per-vendor counts by classification;
  - recent `audit_logs` rows.

---

## 3. Provenance model

### 3.1 Kinds of source reference

| kind | Mandatory locator | `display_ref` example |
|---|---|---|
| excel_cell / excel_range | document, sheet, cell (plus merged range), quoted cell text | `PDS_P-101.xlsx › Sheet1!C14`, `'Pump Data'!C14:E14` |
| pdf_text_span | document, page, bbox, character offsets, extractor | `Spec_P-101.pdf › Page 4, "6.3 Testing"` |
| pdf_table_cell | plus table, row, column (1-based) | `PDS_P-101.pdf › Page 3, Table 2, Row 4` |
| pdf_ocr_region | page, bbox, OCR engine and version, OCR confidence, DPI, page-image artifact | `… › Page 2, Table 1, Row 6 (OCR 0.71)` |
| manual_entry | user and reason. Any cited evidence is linked by edges | `Entered by A. Engineer: "…"` |
| rule_derivation | rule and version, formula, snapshot of inputs, plus edges to inputs | `Rule DRV-DP-001 v1` |
| template_default | template document and cell | `MDS_Template.xlsx › MDS!E40` |
| demo_assumption | assumption code and reason | `DEMO ASSUMPTION DA-003` |

### 3.2 Locator rules

**Excel**

- The workbook is the `documents` row; its sha256 pins the exact file bytes.
- Cells use A1 notation. For merged cells, the anchor is the top-left cell and `merged_range` is stored.
- Each workbook is loaded twice: `data_only=False` to read formulas, and `data_only=True` to read cached values. If a formula has no cached value, the field becomes `value_unparseable` with issue `formula_without_cached_value`. Formulas are never evaluated by the system. **Synthetic files must contain literal values, not formulas.**
- openpyxl runs in normal mode, not read-only, because read-only worksheets don't expose merged ranges.
- `.xls` files use xlrd 2.x with `formatting_info=True`, which is needed for merged cells.

**PDF**

- Positions are PDF points with a top-left origin (pdfplumber's system). Docling's bottom-left bboxes are converted at ingest: `top = page_height − t`.
- Page size is stored so the viewer can scale the highlight.
- Character offsets are only valid for the extractor and version recorded. The bbox works regardless of extractor.

**OCR**

- `ocr_confidence` is the mean word confidence of the matched tokens.
- The page image OCR ran on is stored with its sha256.
- OCR-derived values always set `requires_attention`.

**Quotes**

- A quote from the LLM is accepted only if it appears verbatim in the source text, after normalising whitespace and hyphenation. The stored quote is the substring taken from the source.
- If it can't be found, the classification is UNCLEAR.

### 3.3 Lineage query

```sql
WITH RECURSIVE lineage(sr_id, depth, via) AS (
  SELECT source_reference_id, 0, role FROM mds_field_value_sources WHERE mds_field_value_id = :fv
  UNION ALL
  SELECT i.input_source_reference_id, l.depth + 1, i.input_role
  FROM source_reference_inputs i JOIN lineage l ON i.source_reference_id = l.sr_id)
SELECT sr.kind, sr.display_ref, l.depth, l.via FROM lineage l JOIN source_references sr ON sr.id = l.sr_id ORDER BY depth;
```

### 3.4 Worked chains for P-101

**(a) Rated flow (extracted, converted, rounded).**

The chain runs like this:

1. `sr1`: kind excel_cell, `Sheet1!C14`, label `B14` "Rated flow", unit cell `D14` "USgpm", quote "528".
2. `ef1`: 528 USgpm → `normalised_value` 119.921845317 m³/h. `conversion_method` is recorded. The confidence is computed (§3.5).
3. `mfv1` in Draft 2, which becomes Revision 1:
   - `value_numeric` = 120, with `mds_rounding` under DA-001;
   - `normalised_value_unrounded` = 119.921845317;
   - original value "528 USgpm";
   - `primary_source_reference_id` = `sr1`;
   - `review_status` = verified.
4. Compliance result `cr1`:
   - method `numeric_min`, `calc_details` = {required 120, offered 115, operator ≥, tolerance 0 %, shortfall 4.1667};
   - result DEVIATING, explanation "Vendor flow is 4.17% below the required rated flow";
   - evidence: `Offer_VendorA.pdf › Page 2, Table 1, Row 3`, quote "115 m³/h at rated head".

Arithmetic check: 528 × 231 in³/min = 1.998697421952 m³/min = 119.92184531712 m³/h.

**(b) Casing material (engineer-sourced).**

- Draft value: `sr20` with kind `demo_assumption`, code DA-003. The field has `is_demo_assumption=true` and `requires_attention=true`.
- If the engineer edits it:
  - A new reference `sr21` (kind `manual_entry`) records the user and reason.
  - Edges link it to the cited material specification page (`cited_evidence`) and to `sr20` (`corrected_from`).
  - The old link changes role to `previous_primary`.
  - An `engineer_reviews` row stores the previous and new state.

**(c) Rule-derived value (only if Q14 allows derivations).**

- `sr30` has kind `rule_derivation`: `DRV-DP-001 v1`, formula "discharge_pressure_rated − suction_pressure_rated (both gauge)".
- It stores a snapshot of the inputs plus edges to the two input references.
- The value has `value_origin=rule_derived` and `confidence=NULL`.
- If the two inputs have different pressure bases, the rule doesn't run and raises `pressure_basis_mismatch`.

### 3.5 Confidence

Confidence is deterministic and the basis is stored. It is never random.

```
confidence = method_prior × label_match × ocr_confidence × quote_factor
```

| Factor | Meaning |
|---|---|
| `method_prior` | Prior for the extraction method (DA-007, uncalibrated): excel_cell 0.95, excel_table 0.93, pdf_table 0.90, pdf_text 0.85, llm_structured 0.80, pdf_ocr 0.85, demo_adapter 0.50 |
| `label_match` | 1.0 for an exact alias. For a fuzzy match the score is used if ≥ 0.85; below that nothing is extracted |
| `ocr_confidence` | OCR-derived values only |
| `quote_factor` | LLM values only: 1.0 when the quote is verified. If it isn't, the candidate is rejected |

- Each factor is stored in `confidence_basis`.
- Fields below the threshold (DA-008) get `requires_attention`.
- The priors are calibrated against the gold set in Phase 6.

### 3.6 How unit normalisation is stored

| Situation | `conversion_status` | Normalised value | Severity |
|---|---|---|---|
| Already in the canonical unit / recognised unit with the same dimension and a clear basis | `not_required` / `converted` | stored | – |
| Bare "gpm" or "HP" with no project unit policy | `ambiguous_unit` | NULL | warning |
| "bar" or "psi" with no g/a marker on a gauge or absolute field | `ambiguous_basis` | NULL | error |
| Gauge value on an absolute field, or the reverse (no atmospheric reference is assumed) | `basis_mismatch` | NULL | error |
| cSt on a cP field, bar on a head field | `incompatible_dimension` | NULL | error |
| Unknown unit, missing unit, or a value that won't parse | `unrecognised_unit` / `unit_missing` / `value_unparseable` | NULL | error |

These conversions deliberately bypass Pint:

- **NPS ↔ DN** uses the lookup table `d:/Techgium/config/units/pipe_sizes.yaml`.
- **Flange Class and PN** are never converted between each other.
- **Head ↔ pressure** happens only through an approved rule that takes specific gravity as input.

### 3.7 Traceability metric

A populated field has a "working link" if its lineage ends in a document reference whose blob sha256 still matches, and whose sheet/cell exists or whose page is within the page count with a bbox inside the page.

- Engineer-sourced and demo-assumption fields are reported as a separate category.
- `python -m app.cli eval traceability` reports results separately for Excel, text PDF and scanned PDF.

---

## 4. MDS versioning and approval

```mermaid
stateDiagram-v2
  [*] --> draft : generate (Draft N)
  draft --> draft : field edits (engineer_reviews)
  draft --> discarded : regenerate or discard (reason)
  draft --> in_review : submit (engineer)
  in_review --> draft : return with reason (lead)
  in_review --> approved : approve (lead, re-auth, gate passed)
  approved --> approved : release to vendors (flag)
  approved --> superseded : newer revision approved
```

**Naming.**

- `draft_number` goes up by one across all drafts of an MDS.
- `revision_number` is max + 1, set at approval.
- Example: Revision 1 can come from Draft 2. The UI shows "Revision 1 (Engineer Approved)".
- "New draft from approved" creates Draft N+1 with `parent_revision_id` set and copies values and sources (`carried_forward_from_id`). The approved revision stays authoritative until the new one is approved.

**Demo path.**

1. Draft 1 is generated from the PDS Excel file.
2. The project specification PDF is uploaded and the MDS regenerated. This creates Draft 2; Draft 1 is discarded.
3. The engineer resolves conflicts, verifies flagged fields and submits.
4. The lead engineer approves, producing Revision 1 (Engineer Approved).

**What carries forward on regeneration.**

- Values from `manual_entry` or `demo_assumption`, and fields marked N/A, are carried forward. Each gets an `engineer_reviews` row with action `carry_forward`.
- Conflict resolutions persist automatically in `field_conflicts`.
- If new evidence disagrees with a carried-forward value, the field becomes `unresolved_conflict`. The system never picks silently.

**Approval gate.** All checks run server-side in one transaction:

1. The revision is locked `FOR UPDATE`, is `in_review`, and its `row_version` matches.
2. The approver is a lead engineer; if `require_independent_approver` is set, not the submitter. The password has been re-entered.
3. Every required field (party purchaser or both) is `populated` or `not_applicable`.
4. No field anywhere is `unresolved_conflict` or `unclear`.
5. Every source blob in the lineage passes a sha256 re-check.
6. Every field flagged `requires_attention` has been reviewed.
7. A fresh pre-approval validation run finds no unacknowledged errors (only a lead can acknowledge an error, with a reason) and no unacknowledged warnings (any engineer can acknowledge, with a reason).
8. The client's `expected_content_sha256` matches the hash recomputed on the server.
9. The template is approved, or it is the built-in demo template and the approval statement says so.

If the gate fails, the API returns 422 with the full list of blockers. `mds.revision_approval_blocked` is audited in a separate transaction.

If it passes, one transaction:
- sets `revision_number`, `status`, `approved_*` and `content_sha256`;
- moves the previous approved revision to `superseded`;
- inserts the `approvals` row, whose statement includes the field count and hash;
- writes the audit events.

**Content hash.** `sha256` of canonical JSON (`sort_keys`, compact separators, Decimals formatted with `'f'`) built from:
- `mds_document_id`, `draft_number`, schema version, template;
- a list sorted by `field_key` of each field's status, value, unit, basis, text/json, origin, primary source, N/A reason and compliance flag.

The hash is printed in the footer of exported files. `GET /api/mds-revisions/{id}/verify` recomputes it.

**Immutability is enforced in four layers.**
1. Triggers.
2. No DELETE grant.
3. The content hash, rechecked by `python -m app.cli integrity verify`.
4. The hash embedded in exports.

Any change to an approved MDS needs a new draft.

**Field-level change history.** Each engineer action writes one `engineer_reviews` row (previous state, new state, reason, actor, time). An audit event is written in the same transaction. The approval status comes from `approvals`.

**Operations that need a DB transaction** (row locks in brackets):

- Upload or replace a document. The blob is renamed into place before the transaction.
- Save extraction results (job `FOR UPDATE`).
- Generate or regenerate a draft (`mds_documents` `FOR UPDATE`).
- Any field edit (`row_version` check, plus revision `FOR SHARE`).
- Acknowledge a validation result.
- Submit or return a revision.
- **Approve** (revision plus previous approved revision `FOR UPDATE`).
- Create a new draft from an approved revision.
- Release to vendors.
- Persist a compliance run (computed outside the transaction; it reads only the immutable approved revision).
- Override a classification. In the same transaction: create or withdraw the deviation, and mark TBE scores stale.
- Save a TBE configuration (deferred weight-sum check at commit).
- Calculate TBE (a new `calculation_seq`).
- Override a TBE score.
- Approve a TBE.

**Pinning compliance to one approved revision.**

- A trigger requires the revision to be approved when a run is inserted.
- Composite foreign keys tie each result to its run's revision.
- Superseded baselines make old runs stale (view). The UI shows "re-run against Revision 2".
- TBE creation and approval require every run to be current.

---

## 5. Data rules for compliance, deviations, clarifications and TBE

**How a classification is reached:**

1. Nothing found in any offer document → **MISSING**. `search_scope` records what was searched.
2. The vendor states conflicting values → **UNCLEAR**.
3. If a deterministic numeric or designation check applies, it is the deciding check. The LLM text result is recorded, and any disagreement sets `has_method_disagreement`; it never overrides.
4. Otherwise the text check decides, but only with a verified quote; without one the result is UNCLEAR.
5. If the check itself fails → UNCLEAR with `check_error`.

**How the five deck rows come out of this logic:**

| Row | Deciding check | Result |
|---|---|---|
| Rated flow | `numeric_min`, 115 vs 120 | DEVIATING |
| Seal plan | Quote "Plan 53A offered" verified, then designation 53A ≠ 53B | DEVIATING |
| Casing material | Presence: nothing found | MISSING |
| Hydrotest | Text check: no pressure stated | UNCLEAR |
| Motor | Exact match on 30 kW and on IP55 | COMPLIANT |

- Display rows such as "motor" combine their atomic results using the precedence deviating > missing > unclear > compliant. Scores always use the atomic results.
- When no LLM is available, the check-method text says "Text check (DEMO keyword adapter - not AI)".

**Deviations.**

- Every DEVIATING result automatically gets a deviation record.
- An override away from DEVIATING sets the record to `withdrawn`, with the override's reason.
- Severity stays NULL until an engineer sets it. `proposed_severity` (DA-011) is shown as "Proposed (config)".

**Clarifications.**

- Questions come from deterministic templates per field and class. They are filled only with the approved MDS value and stored vendor evidence.
- With the demo data they reproduce the deck's four sentences word for word.
- COMPLIANT results get no question ("No clarification needed").
- LLM rephrasing is off by default.

**TBE.**

Definitions:
- R(v) = the results for vendor offer v that are in scope. N = |R|.
- C = compliant count. M = missing count.
- D = the vendor's open deviations (not `withdrawn` or `resolved`).
- p = configured severity points.

Formulas:
- S_tc = 100·C/N
- S_c = 100·(N−M)/N
- S_ds = 100·max(0, 1 − Σp(sev)/(N·p_max))
- Overall = Σ w·S / 100

All arithmetic is Decimal, rounded half-up to 3 decimal places.

A score is complete only if N > 0, there are no check errors, every deviation in D has an engineer-set severity, and the run isn't stale. Otherwise the score is NULL, the reasons are listed, and ranking is off. **No ranking is ever based on invented data.**

Unit-test fixture: results {D, D, M, U, C, C}, both deviations major, points 1/3/5, weights 50/30/20:
- S_tc = 33.333
- S_ds = 80.000
- S_c = 83.333
- Overall = 57.333

---

## 6. Audit log

```sql
audit_logs(id bigint GENERATED ALWAYS AS IDENTITY PK, chain_seq bigint UNIQUE NOT NULL, occurred_at timestamptz NOT NULL,
  actor_type text CHECK IN ('user','system','worker'), actor_user_id → users, actor_display text NOT NULL, actor_role text,
  action text CHECK (~ '^[a-z_]+(\.[a-z_]+)+$'), entity_type text, entity_id uuid, entity_label text, project_id → projects,
  before jsonb, after jsonb, reason text, request_id uuid, client_ip inet, user_agent text, prev_hash bytea, row_hash bytea NOT NULL,
  CHECK (actor_type<>'user' OR actor_user_id IS NOT NULL))
```

**The `dsp_audit_chain()` trigger** runs BEFORE INSERT:

1. Takes `pg_advisory_xact_lock(hashtext('dsp_audit_chain'))`.
2. Reads the last `chain_seq` and `row_hash`.
3. Sets `chain_seq + 1`, `occurred_at = clock_timestamp()` and `prev_hash`.
4. Sets `row_hash = sha256(prev_hash || jsonb_build_object(seq, epoch microseconds, actor, action, entity, project, before, after, reason, request_id)::text)`.

Notes on the design:
- Epoch microseconds keep the hash independent of the session TimeZone. `jsonb::text` output is deterministic.
- The chain is ordered by `chain_seq`, not `id`, because identity values are assigned before the lock is taken.
- `dsp_audit_verify()` replays the chain in SQL and returns the first broken `chain_seq`.

**Enforcement:**
- `dsp_app` has only INSERT and SELECT.
- A trigger blocks UPDATE, DELETE and TRUNCATE, which also stops the schema owner.
- The hash chain detects edits by a superuser who disabled the triggers.
- The current head of the chain is printed in MDS and TBE exports.

The lock serialises audit writes until commit. That is fine for 4 users; the audit insert is made the last statement in each transaction to keep it short.

**How rows get written:**
- Middleware assigns a `request_id` (accepting `X-Request-ID`). `contextvars` carry the actor and role.
- `AuditService.record(session, action, entity, before, after, reason, project_id, entity_label)` is called inside the service function's transaction.
- `before` and `after` are Pydantic projections that exclude secrets, prompt text and file bytes.
- Bulk system writes produce one summary event with counts.
- Denied or failed attempts are written in a separate transaction: login failures, blocked approvals, rejected uploads.
- Every route that changes data must declare `openapi_extra={"x-audit-actions": [...]}`. A test enforces this.

**Event catalogue:**

| Area | Events |
|---|---|
| Admin and auth | `auth.login_succeeded`, `auth.login_failed`, `auth.logout`, `auth.account_locked`, `auth.reauth_failed`, `user.created`, `user.updated`, `user.role_changed`, `user.deactivated`, `project.member_added`, `project.member_role_changed`, `project.member_removed`, `settings.project_updated`, `settings.model_adapter_changed`, `config.field_schema_loaded`, `config.field_schema_frozen`, `config.rule_loaded`, `config.rule_approval_changed`, `config.template_registered`, `config.template_approved`, `audit.chain_verified`, `integrity.verified` |
| Module 1 | `project.created`, `project.updated`, `project.archived`, `equipment.created`, `equipment.updated`, `equipment.deleted`, `document.uploaded`, `document.upload_rejected`, `document.replaced`, `document.deleted`, `document.downloaded`, `extraction.job_queued`, `extraction.job_started`, `extraction.job_succeeded`, `extraction.job_failed`, `extraction.job_cancelled`, `extraction.field_accepted`, `extraction.field_rejected`, `conflict.detected`, `conflict.resolved` |
| Module 2 | `validation.run_completed`, `validation.result_acknowledged`, `mds.document_created`, `mds.draft_generated`, `mds.draft_regenerated`, `mds.draft_discarded`, `mds.export_generated`, `mds.validation_report_exported` |
| Module 3 | `mds.field_verified`, `mds.field_corrected`, `mds.field_unit_changed`, `mds.field_manual_value_entered`, `mds.field_marked_not_applicable`, `mds.field_proposal_accepted`, `mds.field_proposal_rejected`, `mds.field_conflict_resolved`, `mds.field_compliance_scope_changed`, `mds.field_reverted`, `comment.added`, `mds.revision_submitted`, `mds.revision_returned`, `mds.revision_approved`, `mds.revision_approval_blocked`, `mds.revision_superseded`, `mds.revision_new_draft_created`, `mds.revision_released` |
| Module 4 | `vendor.created`, `vendor.updated`, `vendor_offer.created`, `vendor_offer.withdrawn`, `compliance.run_started`, `compliance.run_completed`, `compliance.run_failed`, `compliance.run_superseded`, `compliance.result_overridden` |
| Module 5 | `clarification.generated`, `clarification.edited`, `clarification.approved`, `clarification.rejected`, `clarification.issued`, `clarification.response_recorded`, `clarification.closed`, `clarification.exported`, `deviation.created`, `deviation.severity_set`, `deviation.updated`, `deviation.status_changed`, `deviation.withdrawn`, `deviation.disposition_approved`, `tbe.config_created`, `tbe.config_updated`, `tbe.config_activated`, `tbe.evaluation_created`, `tbe.scores_calculated`, `tbe.score_overridden`, `tbe.evaluation_submitted`, `tbe.evaluation_returned`, `tbe.evaluation_approved`, `tbe.export_generated` |

---

## 7. Users, roles and authentication

Each person has a global `system_role` (admin or user) plus a per-project role. The mentor gets a lead_engineer account.

| Action | viewer | engineer | lead_engineer | admin (not a member) |
|---|---|---|---|---|
| View data, sources, results and audit history | Y | Y | Y | – |
| Create projects and tags; upload, replace or delete documents (reason); run extraction | – | Y | Y | create project only |
| Edit drafts, resolve conflicts, mark N/A, acknowledge warnings, submit | – | Y | Y | – |
| Acknowledge errors; **approve or return an MDS**; release to vendors; approve templates; mark rules mentor-approved | – | – | Y | – |
| Vendors and offers, compliance runs, overrides (reason), clarifications, deviation severity, TBE configuration, calculation and score overrides | – | Y | Y | – |
| Approve a deviation disposition; approve the final TBE | – | – | Y | – |
| Manage users and memberships; global settings; verify the audit chain | – | – | – | Y |

**Separation of duties.** `require_independent_approver` defaults to true: the approver must not be the submitter. `independent_of_submitter` is recorded, and the UI badges a self-approval. An admin can't approve engineering content unless they are also a lead engineer on that project.

**Authentication:**
- argon2id hashing via `pwdlib[argon2]`.
- Users are created by CLI. There is no self-registration and no default passwords.
- The session cookie `dsp_session` is HttpOnly and SameSite=Strict. The DB stores only the sha256 of the token.
- Sessions expire after 60 minutes idle or 12 hours absolute.
- CSRF protection uses a double-submit header.
- 5 failed logins lock the account for 15 minutes.
- Every approval endpoint requires the password again.
- The AI can't approve anything by construction: there is no system user, and every approval, override and review row has a NOT NULL human actor.

---

## 8. Centrifugal pump field schema (version 1.0.0, configurable, not exhaustive)

### 8.1 Unit sets (`d:/Techgium/config/units/unit_sets.yaml` and `dsp_units.txt`)

| Set | Canonical unit | Accepted units | Ambiguous or rejected |
|---|---|---|---|
| FLOW | m³/h | m3/h, m³/h, m3/hr, USgpm, gpm(US), UKgpm, L/s, L/min, m3/s, m3/d | bare "gpm" |
| P_GAUGE / P_ABS / P_DIFF | bar with basis gauge / absolute / differential | bar g, barg, psig, kPa g, MPa g, kg/cm²g / bar a, bara, psia, kPa a / bar, psi, kPa | No g/a marker → ambiguous. Wrong basis → mismatch |
| TEMP | °C | °C, °F, K | – |
| HEAD | m | m, ft | pressure units |
| LEN | mm | mm, in | – |
| POWER | kW | kW, W, MW, hp(mech), PS/CV | bare "HP" (mechanical, electrical and metric horsepower all exist) |
| SPEED / VISC_DYN / VISC_KIN / DENSITY | rpm / mPa·s / mm²/s / kg/m³ | rpm, r/min / cP, Pa·s / cSt / g/cm³, lb/ft³ | cSt on VISC_DYN and cP on VISC_KIN are incompatible |
| VOLT / FREQ / TIME / PCT / DIMLESS | V / Hz / h / % / – | V, kV / Hz / h, hr / %, fraction / – | – |

`dsp_units.txt` defines `USgpm = 231*inch**3/minute`, `UKgpm = 4.54609*liter/minute`, `hp_mech = 550*foot*force_pound/second`, `hp_elec = 746*watt` and `hp_metric = 75*kilogram_force*meter/second`.

Golden tests:
- 528 USgpm → 119.921845317 m³/h
- 10 bar g → 145.037737730 psig
- 100 °C → 212 °F
- 150 mm → 5.90551181102 in
- 30 kW → 40.2306621 hp(mech), only when the hp policy is set

### 8.2 Field table

Column meanings:
- **Lvl**: requirement level. R = required, Rec = recommended, O = optional. The required list is DA-010.
- **Party**: P = purchaser, V = vendor, B = both.
- **Check source**: (D) = from the deck's worked example; (A) = demo assumption DA-006; (S) = structural.
- **Prec**: display precision in decimal places (DA-002).
- **Demo**: ★ marks fields in the P-101 deck rows. "syn" marks synthetic supporting values (DA-014).

| Group | key | Display name | Type / unit set | Lvl | Party | Check | Prec | Demo |
|---|---|---|---|---|---|---|---|---|
| 1 general_information | equipment_tag | Equipment tag | text | R | B | exact (S) | – | ★ P-101 |
| 1 | service_description | Service | text | R | P | info_only | – | syn |
| 1 | pump_type | Pump type | enum (project vocabulary) | R | B | enum_match (A) | – | syn |
| 1 | applicable_standard | Applicable pump standard | enum (vocabulary) | R | B | enum_match (A) | – | syn |
| 1 | pumps_operating_standby | Pumps operating / standby | text | Rec | P | exact (A) | – | |
| 1 | installation_location | Installation / site | text | O | P | info_only | – | |
| 1 | hazardous_area_classification | Hazardous area classification | text | Rec | P | text_clause (A) | – | |
| 2 operating_conditions | pumped_liquid | Pumped liquid | text | R | P | info_only | – | syn |
| 2 | operating_temperature | Operating temperature (normal) | TEMP | R | B | exact (A) | 1 | syn |
| 2 | operating_temperature_max | Operating temperature (max) | TEMP | Rec | B | exact (A) | 1 | |
| 2 | operating_temperature_min | Operating temperature (min) | TEMP | O | B | exact (A) | 1 | |
| 2 | specific_gravity | Specific gravity at operating temperature | DIMLESS | R | B | exact (A) | 3 | syn |
| 2 | density | Density at operating temperature | DENSITY | O | B | exact (A) | 1 | |
| 2 | viscosity_dynamic | Viscosity (dynamic) | VISC_DYN | Rec | B | exact (A) | 2 | syn |
| 2 | viscosity_kinematic | Viscosity (kinematic) | VISC_KIN | O | B | exact (A) | 2 | |
| 2 | vapour_pressure | Vapour pressure at operating temperature | P_ABS | R | B | exact (A) | 3 | syn |
| 2 | suction_pressure_rated | Suction pressure (rated) | P_GAUGE | R | B | exact (A) | 2 | syn |
| 2 | suction_pressure_max | Suction pressure (max) | P_GAUGE | Rec | P | info_only | 2 | |
| 2 | discharge_pressure_rated | Discharge pressure (rated) | P_GAUGE | R | B | exact (A) | 2 | syn |
| 2 | differential_pressure | Differential pressure | P_DIFF | Rec | B | exact (A) | 2 | |
| 2 | npsh_available | NPSH available | HEAD | R | P | info_only (input to a proposed NPSH rule) | 2 | syn |
| 2 | liquid_hazards_solids | Corrosive / solids / hazard notes | text | O | P | text_clause (A) | – | |
| 3 hydraulic_performance | rated_flow | Rated flow | FLOW | R | B | numeric_min, tolerance 0 % (D, DA-005) | 1 (MDS rounding DA-001) | ★ 120 m³/h (PDS 528 USgpm) |
| 3 | normal_flow | Normal flow | FLOW | Rec | B | exact (A) | 1 | |
| 3 | minimum_process_flow | Minimum process flow | FLOW | O | P | info_only | 1 | |
| 3 | differential_head_rated | Differential head (rated) | HEAD | R | B | numeric_min (A) | 1 | syn |
| 3 | rated_speed | Rated speed | SPEED | O | V | info_only | 0 | |
| 3 | npsh_required | NPSH required at rated flow | HEAD | O | V | rule_expression (proposed; margin from mentor) | 2 | |
| 3 | min_continuous_stable_flow | Minimum continuous stable flow | FLOW | O | V | rule_expression (proposed) | 1 | |
| 3 | efficiency_rated | Efficiency at rated point | PCT | O | V | info_only | 1 | |
| 3 | absorbed_power_rated | Absorbed power at rated point | POWER | O | V | info_only (input to a proposed motor-margin rule) | 1 | |
| 3 | shutoff_head | Shut-off head | HEAD | O | V | info_only | 1 | |
| 3 | impeller_diameter_rated / _max | Impeller diameter (rated / max) | LEN | O | V | info_only | 0 | |
| 3 | performance_curve_ref | Performance curve reference | text | Rec | V | presence (A) | – | |
| 4 design_conditions | design_pressure | Design pressure (casing) | P_GAUGE | R | P | numeric_min against vendor casing_mawp (A) | 2 | syn |
| 4 | design_temperature | Design temperature | TEMP | R | P | numeric_min against casing_design_temperature (A) | 1 | syn |
| 4 | min_design_metal_temperature | Minimum design metal temperature | TEMP | O | P | numeric_max (A) | 1 | |
| 4 | corrosion_allowance | Corrosion allowance | LEN | Rec | B | numeric_min (A) | 1 | |
| 4 | ambient_temperature_range | Ambient temperature range | text | O | P | info_only | – | |
| 5 mechanical_construction | casing_mawp | Casing MAWP | P_GAUGE | O | V | (target of design_pressure; hydrotest reference) | 2 | |
| 5 | casing_design_temperature | Casing design temperature | TEMP | O | V | (target of design_temperature) | 1 | |
| 5 | casing_split | Casing split | enum: axial / radial | O | B | enum_match (A) | – | |
| 5 | casing_mounting | Casing mounting | enum: foot / centreline / vertical_inline / vertical_suspended | O | B | enum_match (A) | – | |
| 5 | impeller_type | Impeller type | enum: closed / semi_open / open | O | B | enum_match (A) | – | |
| 5 | number_of_stages | Number of stages | integer | O | B | exact (A) | 0 | |
| 5 | suction_nozzle_size / discharge_nozzle_size | Suction / discharge nozzle size | designation (NPS↔DN table) | Rec | B | exact (A) | – | |
| 5 | suction_nozzle_rating_facing / discharge_… | Nozzle rating and facing | designation (Class/PN + RF/RTJ/FF; never converted) | Rec | B | exact (A) | – | |
| 5 | coupling_type / baseplate | Coupling / baseplate | text | O | B | text_clause (A) | – | |
| 5 | casing_coating | Casing coating / painting | text | O | B | text_clause (A) | – | |
| 6 materials_of_construction | material_class | Material class designation | text | O | B | enum_match (A) | – | |
| 6 | casing_material | Casing material and grade | text (material aliases) | R | B | enum_match; no vendor value → MISSING (D) | – | ★ DA-003 "ASTM A216 Grade WCB" |
| 6 | impeller_material / shaft_material | Impeller / shaft material | text | R | B | enum_match (A) | – | syn |
| 6 | wear_ring_material / shaft_sleeve_material / bolting_material | Wear ring / sleeve / bolting material | text | O | B | enum_match (A) | – | |
| 7 shaft_sealing | seal_type | Shaft seal type | enum: mechanical_seal / packing | R | B | enum_match (A) | – | syn |
| 7 | seal_arrangement | Seal arrangement | enum: 1 / 2 / 3 | Rec | B | enum_match (A) | – | |
| 7 | seal_plan | API 682 seal plan(s) | designation list (e.g. ["53B"]) | R | B | text_clause + designation match (D) | – | ★ Plan 53B |
| 7 | seal_manufacturer | Seal manufacturer | text | O | V | info_only | – | |
| 7 | barrier_buffer_fluid | Barrier / buffer fluid | text | O | B | text_clause (A) | – | |
| 8 bearings_lubrication | bearing_type_radial / bearing_type_thrust | Radial / thrust bearing type | text | O | B | text_clause (A) | – | |
| 8 | lubrication_method | Lubrication method | enum: grease / oil_ring / oil_mist / pressurised_oil | Rec | B | enum_match (A) | – | |
| 8 | bearing_life_l10 | Bearing rated life (L10) | TIME | O | B | numeric_min (A) | 0 | |
| 8 | bearing_housing_seals | Bearing housing seals | text | O | B | text_clause (A) | – | |
| 9 driver_motor | driver_type | Driver type | enum: electric_motor / steam_turbine / other | R | B | enum_match (A) | – | syn |
| 9 | motor_rated_power | Motor rated power | POWER | R | B | exact (D) | 1 | ★ 30 kW |
| 9 | motor_voltage / motor_frequency | Motor voltage / supply frequency | VOLT / FREQ | R | B | exact (A) | 0 | syn |
| 9 | motor_phases | Phases | integer | Rec | B | exact (A) | 0 | |
| 9 | motor_enclosure_ip | Motor enclosure protection (IP code) | designation IPxx | R | B | exact (D) | – | ★ IP55 |
| 9 | motor_ex_protection | Motor explosion protection | text | Rec | B | text_clause (A) | – | |
| 9 | motor_efficiency_class / motor_insulation_class | Efficiency class / insulation class | enum IE2–IE4 / B, F, H | O | B | enum_match (A) | – | |
| 9 | motor_speed | Motor speed | SPEED | O | B | info_only | 0 | |
| 10 testing_inspection | hydrotest_requirement | Hydrostatic test requirement | expression `{multiplier: 1.5, reference: casing_mawp}` | R | B | text_clause, plus a numeric follow-up when the vendor states a pressure and MAWP (D, DA-004) | – | ★ 1.5 × MAWP |
| 10 | performance_test / npsh_test / mechanical_run_test | Performance / NPSH / mechanical run test | enum: witnessed / observed / non_witnessed / not_required | Rec/O | B | text_clause (A) | – | |
| 10 | material_certification | Material certification | text | Rec | B | enum_match (A) | – | |
| 10 | inspection_witness_points | Inspection / witness points | text | O | B | text_clause (A) | – | |
| 11 documentation_requirements | doc_vendor_datasheet / doc_performance_curve | Completed vendor data sheet / performance curve | boolean | R | P | presence (A) | – | |
| 11 | doc_ga_drawing / doc_seal_system_drawing | GA drawing / seal system drawing | boolean | Rec | P | presence (A) | – | |
| 11 | doc_cross_section / doc_test_procedures | Cross-section drawing / test procedures | boolean | O | P | presence (A) | – | |
| 11 | doc_vdrl | Vendor document requirements list | text | O | P | text_clause (A) | – | |

"Required for MDS" means requirement level R with party P or B.

### 8.3 YAML formats

```yaml
# d:/Techgium/config/field_schemas/centrifugal_pump/1.0.0.yaml
schema_key: centrifugal_pump
version: 1.0.0
status: draft                         # -> frozen at M1 (week 2); frozen files are hash-locked
label: "Centrifugal pump field schema - initial, configurable, not exhaustive"
groups:
  - {key: general_information, name: General information, order: 1}
  # ... the 11 groups, in the order of the field table
fields:
  - key: rated_flow
    name: Rated flow
    group: hydraulic_performance
    data_type: quantity
    unit_set: FLOW
    requirement_level: required       # DA-010
    party: both
    source_labels: ["rated flow", "rated capacity", "capacity, rated", "Q rated"]
    display_precision: 1
    mds_rounding: {decimals: 0, mode: ROUND_HALF_UP, assumption: DA-001}
    validation_rules: [SYS-REQ-001, SYS-POS-001]
    compliance:
      method: numeric_min
      vendor_field: rated_flow
      tolerance: {kind: relative_percent, value: "0", assumption: DA-005}
      origin: deck_worked_example
      explanation: "Vendor flow is {shortfall_pct}% below the required rated flow"
      proposed_deviation_severity: {value: major, assumption: DA-011}
      clarifications:
        deviating: "Please confirm {required_display} at rated head or submit a revised performance curve."
        missing:   "Please state the rated flow offered at rated head in {display_unit}."
    demo_p101: true
  - key: seal_plan
    name: API 682 seal plan
    group: shaft_sealing
    data_type: designation
    designation: {vocabulary: seal_plans, normalise: "(?i)(?:plan\\s*)?(\\d{1,2}[A-Z]?)"}
    requirement_level: required
    party: both
    compliance:
      method: text_clause
      deterministic_followup: designation_match
      origin: deck_worked_example
      clarifications: {deviating: "Please confirm Plan {required_text} can be supplied, or justify Plan {offered_text}."}
  - key: hydrotest_requirement
    name: Hydrostatic test requirement
    group: testing_inspection
    data_type: expression
    expression: {kind: multiplier, reference_fields: [casing_mawp], parser: "(?i)(\\d+(?:\\.\\d+)?)\\s*[x×*]\\s*MAWP"}
    compliance:
      method: text_clause
      deterministic_followup: {kind: numeric_min_expression, reference: casing_mawp, assumption: DA-004}
      clarifications: {unclear: "Please state the hydrotest pressure in {pressure_gauge_unit}."}
```

```yaml
# d:/Techgium/config/units/unit_sets.yaml (excerpt)
P_GAUGE:
  quantity_kind: pressure
  canonical: bar
  basis: gauge
  aliases:
    "bar g": {unit: bar, basis: gauge}
    "psig": {unit: psi, basis: gauge}
    "psia": {unit: psi, basis: absolute}     # recognised -> basis_mismatch
  basis_unknown: ["bar", "psi", "kpa", "mpa"]
```

```yaml
# d:/Techgium/config/rules/centrifugal_pump/validation.yaml (excerpt)
rules:
  - code: VAL-DP-001
    version: 1
    scope: validation
    name: Design pressure covers rated discharge pressure
    logic_type: compare_fields
    params: {left: design_pressure, operator: ">=", right: discharge_pressure_rated, same_basis_required: true}
    severity: error
    approval: {status: demo_assumption, assumption: DA-015}
```

```yaml
# d:/Techgium/config/demo/assumptions.yaml (excerpt)
- code: DA-003
  subject: casing_material requirement for P-101
  value: "ASTM A216 Grade WCB"
  rationale: "Deck defines the requirement but no value."
```

### 8.4 Versioning and configurability

- **Semver.**
  - patch = labels, aliases or clarification text only;
  - minor = new optional fields or new aliases;
  - major = renamed or removed keys, or a changed type or canonical unit.
- **Startup sync.** At startup the loader validates the YAML with Pydantic, computes its sha256 and upserts it into `field_schemas` and `field_definitions`. If a **frozen** version's hash differs from the DB, startup fails with "create a new version".
- **Pinning.** Projects pin a `field_schema_id`. Jobs, revisions and compliance runs record it too. Upgrading a project to a new schema version is an explicit, audited action.
- **One JSON schema per group** is generated with Pydantic `create_model`, named `group.<key>@<version>`, for constrained generation. Every property is `{value, unit, quote, location_hint}` as strings or null.

---

## 9. Document storage

```
DSP_DATA_DIR   (env; host dev: d:/Techgium/var/data, gitignored; container: /data on volume dsp_data)
├── blobs/sha256/<aa>/<bb>/<64-hex>      originals, content-addressed, read-only, de-duplicated
├── artifacts/<document_id>/…            docling.json, page images, sheet grids (sha256 recorded)
├── exports/<project_id>/<export_id>.*   generated outputs (sha256 recorded)
└── tmp/                                 upload staging on the same volume (atomic os.replace)
```

The directory is never mounted as static files and sits outside the frontend build.

**Upload pipeline:**

1. Stream the upload to `tmp/`, hashing and counting bytes as it arrives. Abort if it exceeds `DSP_MAX_UPLOAD_MB` (50).
2. Validate the file.
3. `os.replace` it to the blob path. If that blob already exists, verify it's identical and drop the temp file.
4. Insert the DB row and the audit event in one transaction.

Blobs that never got a DB row are left orphaned. `python -m app.cli storage gc --dry-run` lists orphans older than 24 hours.

**Upload validation:**

| | XLSX | XLS | PDF |
|---|---|---|---|
| Magic bytes | `50 4B 03 04` | `D0 CF 11 E0 A1 B1 1A E1` | `%PDF-` in the first 1024 bytes |
| Structure | `[Content_Types].xml` and `xl/workbook.xml` present; openpyxl opens it | xlrd opens it with `formatting_info=True` | pdfplumber opens it; page count ≤ 300 |
| Rejected | `xl/vbaProject.bin` (macros), more than 10,000 zip entries, more than 200 MB uncompressed, compression ratio above 100:1 | `_VBA_PROJECT_CUR` storage (macros, checked with olefile), encrypted files | Encrypted files. JavaScript is flagged, and the viewer runs pdf.js with scripting off |
| All formats | Extension must be in the allowlist and match the magic bytes. The browser's MIME type is ignored. Zero-byte files are rejected. The original filename is NFC-normalised and used for display only | | |

Rejections return 413, 415 or 422, and `document.upload_rejected` is written to the audit log in a separate transaction.

**Replace and delete:**

- **Replace** creates a new row with `replaces_document_id` set, marks the old row `replaced` with a reason, and queues extraction for the new file.
- **Delete** sets `deleted` with a reason. The blob is always kept, so approved revisions still resolve their sources. The viewer shows a "replaced" or "deleted" banner.
- Inactive documents are excluded from future generation.
- There is no physical purge in the POC.

**Serving:**

- `GET /api/documents/{id}/content` checks project membership, then streams the file with `nosniff`, `Cache-Control: no-store`, `inline` for PDFs (pdf.js) and `attachment` for Excel.
- `GET /api/documents/{id}/sheets/{sheet}/grid?range=` returns cells and merged ranges so the viewer can highlight a cell.
- `python -m app.cli integrity verify` re-hashes all blobs.

---

## 10. Migrations by phase

| Migration | Phase | Contents |
|---|---|---|
| 0001 | 1 | users, sessions, members, projects, equipment, field_schemas, field_definitions, documents, audit_logs |
| 0002 | 1 | Integrity functions: append-only guard, audit chain and verify, documents guard |
| 0003 | 1 | Roles and grants (M1: schema 1.0.0 frozen) |
| 0004 | 2 | Artifacts, extraction jobs, model invocations, source references and inputs, field conflicts, extracted fields |
| 0005 | 3 | Rules, validation, templates, MDS documents, revisions, field values and sources, exports |
| 0006 | 4 | engineer_reviews, approvals, comments, MDS state and immutability triggers |
| 0007 | 5 | Vendors, offers, vendor fields, compliance tables, clarifications, deviations, baseline triggers, deferred foreign keys. Deviations are created here; the register UI comes in Phase 6 |
| 0008 | 6 | TBE tables, weights trigger, TBE approval foreign keys |

---

## 11. Tests for the database rules (`d:/Techgium/backend/tests/db/`)

- **Audit log:**
  - UPDATE, DELETE and TRUNCATE are refused for `dsp_app` (privileges) and for `dsp_owner` (trigger).
  - Tampering is caught: a superuser disables triggers and edits a row, and `dsp_audit_verify` reports that `chain_seq`.
  - Every route that changes data declares its audit actions.
- **MDS:**
  - A populated field without a source is rejected. N/A without a reason is rejected.
  - An approved revision can't be changed, and every forbidden state transition is rejected.
  - Only one open draft and one approved revision exist per MDS.
  - The content hash is stable, and any field change alters it.
- **Compliance:**
  - A compliance result can't reference another revision (composite FK).
  - Runs, offers and TBE evaluations require an approved baseline.
  - MISSING is the only class allowed without evidence.
  - Overrides require a reason and a responsible engineer.
- **TBE:** weights must total 100 at commit, but intermediate states inside a transaction are allowed.
- **Grants:** `dsp_app` holds DELETE only on `user_sessions`.
- **Units:** the golden conversions pass. Ambiguous basis is not converted. cSt↔cP is rejected. "gpm" and "HP" stay ambiguous without a policy.
- **Uploads:** a renamed executable, an `.xlsm` renamed to `.xlsx`, a zip bomb, an encrypted PDF and an oversized file are all rejected.
- **Scoring:** the 57.333 TBE fixture, and the deck's five-row classification fixture, both reproduced by the real logic.

---

## 12. Demo assumptions and open questions

### 12.1 Demo assumptions register (all labelled in the UI and in exports, all editable)

| Code | Assumption |
|---|---|
| DA-001 | Rated flow is rounded to 0 decimal places in the MDS (119.921845317 → 120 m³/h). This reproduces the deck's "120 m³/h (PDS 528 USgpm)" and the 4.17 % shortfall |
| DA-002 | Display precisions (display only) |
| DA-003 | P-101 casing material is "ASTM A216 Grade WCB" |
| DA-004 | The hydrotest numeric follow-up uses the vendor-stated casing MAWP as its reference |
| DA-005 | Numeric tolerance is 0 % |
| DA-006 | Every check method marked (A) in §8.2 |
| DA-007 | Confidence priors for each extraction method |
| DA-008 | Review confidence threshold of 0.85 |
| DA-009 | Conflicts are compared at display precision (conservative) |
| DA-010 | The required-field list |
| DA-011 | Proposed deviation severities (rated flow and seal plan: major) |
| DA-012 | TBE severity points (1/3/5) and the shapes of the TBE formulas |
| DA-013 | TBE weights of 50/30/20 (from the deck, editable) |
| DA-014 | Synthetic P-101 process values; files carry the header "SYNTHETIC - NOT ENGINEERING DATA" |
| DA-015 | Rule VAL-DP-001 is active as a demo assumption |

### 12.2 Questions for the mentor

- **Q1.** Is rounding the MDS rated flow to 120 m³/h acceptable, and which other fields get MDS-level rounding?
- **Q2.** Which fields must be filled before an MDS can be approved?
- **Q3.** Are the (A) check methods and tolerances right? In particular:
  - motor power: exact match, or offered ≥ required?
  - IP code: exact match, or is a higher rating acceptable?
  - differential head: ≥ required?
  - design pressure vs casing MAWP: ≥?
- **Q4.** What tolerance applies when a vendor quotes in another unit, for example hp against a kW requirement?
- **Q5.** For hydrotest, which MAWP is the reference: the vendor's or the MDS design pressure?
- **Q6.** Please confirm the casing material and the approved materials list. Grade equivalence (for example ASTM vs EN) will only be accepted from a mentor-provided table.
- **Q7.** Please define the severity scale, the default severities, the TBE points, and whether accepted deviations still reduce the score.
- **Q8.** Which operating pressure applies in VAL-DP-001?
- **Q9.** Should conflict detection compare values exactly or at display precision?
- **Q10.** What should the review confidence threshold be, and must every OCR-derived value be verified individually?
- **Q11.** What should the project defaults be for bare "gpm", bare "HP" and pressures with no stated basis?
- **Q12.** Is an independent approver required for the MDS and the TBE in the POC?
- **Q13.** Please give the NPSH margin and minimum-flow values, so the proposed rules can be activated.
- **Q14.** May derivation rules (for example Δp = Pd − Ps) fill MDS fields, or only cross-check them?
- **Q15.** Are clarification responses (issued, answered, closed) in scope for the POC?
- **Q16.** Should the deviation register hold only Deviating items, as the deck says?

---

## 13. Contributions to AGENTS.md and to the docs folder

**Rules for AGENTS.md:**

- Use `NUMERIC`/`Decimal` only; never float.
- Never write a populated value without a `source_reference`, and never weaken the traceability constraints.
- Never add UPDATE or DELETE paths to append-only tables, and never grant DELETE.
- Every service function that changes data writes exactly one semantic audit event in the same transaction.
- Approved MDS revisions and TBE evaluations are immutable. Changes go through a new draft.
- Frozen schema YAML files are never edited; create a new version.
- Never auto-convert an ambiguous unit or pressure basis.
- Never hardcode an engineering threshold. Rules come from config with an `approval_status`, and demo values carry a DA code.
- Model output enters only as candidates, with a verified quote.
- Never use the uploaded filename on disk, and never serve uploads through static mounts.
- Use synthetic data only.

**Proposed docs layout.** Put the deck at `d:/Techgium/docs/internal/proposal/09368.pptx.pdf`. Add:

- `d:/Techgium/docs/internal/data-model.md`
- `d:/Techgium/docs/internal/provenance-and-traceability.md`
- `d:/Techgium/docs/internal/mds-versioning-and-approval.md`
- `d:/Techgium/docs/internal/audit-and-accountability.md`
- `d:/Techgium/docs/internal/field-schema.md`
- `d:/Techgium/docs/internal/units-and-normalisation.md`
- `d:/Techgium/docs/internal/document-storage.md`
- ADRs under `d:/Techgium/docs/internal/decisions/` for D1, D4, D6, D8 and D9.

---

**Sources consulted:**

- [PostgreSQL 18 release notes (`uuidv7()`)](https://www.postgresql.org/docs/18/release-18.html)
- [Docker official postgres image (PG18 volume path)](https://hub.docker.com/_/postgres/)
- [Pint issue #1380 (Decimal with offset units)](https://github.com/hgrecco/pint/issues/1380)
- [Pint `default_en.txt` (exact °F offset)](https://github.com/hgrecco/pint/blob/master/pint/default_en.txt)

### Critical Files for Implementation

All five are new files to create:

- d:\Techgium\backend\app\db\models\provenance.py
- d:\Techgium\backend\app\db\models\mds.py
- d:\Techgium\backend\alembic\versions\0002_integrity_triggers.py
- d:\Techgium\backend\app\services\audit.py
- d:\Techgium\config\field_schemas\centrifugal_pump\1.0.0.yaml
