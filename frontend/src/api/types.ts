// TypeScript transcription of docs/architecture/api.md (the HTTP contract).
// Engineering numbers travel as strings (Decimal). IDs are UUID strings. Datetimes are ISO 8601 UTC.

export type Role = "viewer" | "engineer" | "approver" | "admin";
export type Classification = "compliant" | "deviating" | "unclear" | "missing";
export type HpMeans = "mechanical" | "electrical" | "metric";

export interface User {
  id: string;
  username: string;
  display_name: string;
  role: Role;
}

export interface ProjectSettings {
  hp_means?: HpMeans | null;
}

export interface Project {
  id: string;
  code: string;
  name: string;
  client: string | null;
  description: string | null;
  settings: ProjectSettings;
  created_at: string;
  equipment_count: number;
  document_count: number;
}

export interface ProjectCreate {
  code: string;
  name: string;
  client?: string;
  description?: string;
  settings?: ProjectSettings;
}

export interface ProjectUpdate {
  name?: string;
  client?: string;
  description?: string;
  settings?: ProjectSettings;
}

export interface Equipment {
  id: string;
  project_id: string;
  tag: string;
  service: string | null;
  equipment_type: string;
  created_at: string;
}

export interface EquipmentSummary extends Equipment {
  project_code: string;
  mds_state: string | null;
  mds_label: string | null;
  document_count: number;
  offer_count: number;
  tbe_state: string | null;
}

export type WorkflowStageKey =
  | "pds_extraction"
  | "mds_generation"
  | "engineer_review"
  | "vendor_compliance"
  | "tbe";
export type WorkflowState = "completed" | "active" | "pending" | "blocked";

export interface WorkflowStage {
  key: WorkflowStageKey;
  title: string;
  state: WorkflowState;
  detail: string | null;
}

export interface Workflow {
  stages: WorkflowStage[];
}

export type JobKind = "extract_document" | "compliance_run";
export type JobStatus = "queued" | "running" | "succeeded" | "failed";

export interface Job {
  id: string;
  kind: JobKind;
  status: JobStatus;
  target_type: string;
  target_id: string;
  error: string | null;
  result: unknown;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export type DocumentRole = "pds" | "project_spec" | "material_spec" | "vendor_offer" | "other";
export type DocumentStatus =
  | "uploaded"
  | "processing"
  | "processed"
  | "failed"
  | "replaced"
  | "deleted";

export interface DocumentItem {
  id: string;
  project_id: string;
  equipment_id: string | null;
  vendor_offer_id: string | null;
  role: DocumentRole;
  filename: string;
  media_type: string;
  file_kind: "xlsx" | "pdf";
  sha256: string;
  size_bytes: number;
  status: DocumentStatus;
  page_count: number | null;
  scanned_pages: number[];
  warnings: string[];
  uploaded_by_name: string | null;
  created_at: string;
  latest_job: Job | null;
}

export type SourceKind = "excel_cell" | "pdf_table_cell" | "pdf_text_line";

export interface SourceRef {
  id: string;
  document_id: string;
  document_name: string;
  kind: SourceKind;
  sheet: string | null;
  cell: string | null;
  page: number | null;
  /** PDF points (x0, top, x1, bottom); the backend stores them as JSON (strings or numbers). */
  bbox: (string | number)[] | null;
  row_index: number | null;
  col_index: number | null;
  line_index: number | null;
  /** Backend extension beyond api.md: PDF table on the page (0-based). */
  table_index?: number | null;
  label: string | null;
  quote: string | null;
}

export type ExtractionMethod =
  | "excel_cell"
  | "pdf_table_cell"
  | "pdf_text_line"
  | "llm_structured"
  | "pattern_fallback"
  | "rule_derivation"
  | "manual_entry";

export interface ExtractedField {
  id: string;
  field_key: string;
  display_name: string;
  group_key: string | null;
  original_value: string | null;
  original_unit: string | null;
  normalised_value: string | null;
  normalised_unit: string | null;
  pressure_basis: string | null;
  text_value: string | null;
  normalisation_status: string | null;
  normalisation_note: string | null;
  conversion: Record<string, unknown> | null;
  source_document_id: string | null;
  source_location: string | null;
  source: SourceRef | null;
  extraction_method: ExtractionMethod;
  extraction_method_label: string;
  confidence: string | null;
  confidence_factors: Record<string, unknown> | null;
  status: string;
  conflict: boolean;
  flags: string[];
}

export interface Conflict {
  id: string;
  field_key: string;
  display_name: string;
  summary: string;
  status: "open" | "resolved";
  candidates: ExtractedField[];
  chosen_extracted_field_id: string | null;
  resolved_by_name: string | null;
  resolution_reason: string | null;
}

// ---- MDS -------------------------------------------------------------------

export type RevisionState = "draft" | "in_review" | "approved" | "superseded" | "discarded";

export interface RevisionSummary {
  id: string;
  number: number;
  label: string;
  state: RevisionState;
  created_at: string;
  approved_at: string | null;
  approved_by_name: string | null;
}

export interface MdsOverview {
  mds_document_id: string | null;
  revisions: RevisionSummary[];
  current_revision_id: string | null;
}

export interface Derivation {
  rule_id: string;
  proposed_value: string;
  proposed_display: string;
  precision: number | null;
  explanation: string;
  assumption: string | null;
  decision: "pending" | "accepted" | "rejected";
  decided_by_name: string | null;
}

export interface MdsField {
  id: string;
  field_key: string;
  display_name: string;
  group_key: string;
  value_type: string;
  required: boolean;
  original_value: string | null;
  original_unit: string | null;
  normalised_value: string | null;
  normalised_unit: string | null;
  pressure_basis: string | null;
  text_value: string | null;
  /** Backend extension: multiplier of an expression requirement (e.g. hydrotest "1.5 × MAWP"). */
  expression_multiplier?: string | null;
  precision: number | null;
  display_value: string | null;
  status: "populated" | "missing" | "not_applicable" | "conflict";
  source: SourceRef | null;
  source_extracted_field_id: string | null;
  extraction_method: ExtractionMethod | null;
  extraction_method_label: string | null;
  confidence: string | null;
  attention_reasons: string[];
  reviewed: boolean;
  reviewed_by_name: string | null;
  na_reason: string | null;
  manual_reason: string | null;
  derivation: Derivation | null;
  demo_assumptions: string[];
  candidates_count: number;
}

export interface RuleResult {
  rule_id: string;
  severity: "error" | "warning" | "info";
  outcome: string;
  message: string;
  expected: string | null;
  actual: string | null;
  approval_status: string;
  reference: string | null;
  field_keys: string[];
}

export interface GateBlocker {
  code: string;
  message: string;
  field_key?: string | null;
}

export interface Gate {
  ready: boolean;
  blockers: GateBlocker[];
}

export interface Revision extends RevisionSummary {
  content_sha256: string;
  schema_version: string;
  /** Backend extension beyond api.md: label of the field schema the revision was built with. */
  schema_label?: string;
  /** Backend extension beyond api.md: the owning equipment item. */
  equipment_id?: string;
  template_label: string;
  submitted_by_name: string | null;
  submitted_at: string | null;
  issued_at: string | null;
  groups: { key: string; name: string; fields: MdsField[] }[];
  validation: RuleResult[];
  gate: Gate;
  counts: {
    populated: number;
    missing: number;
    not_applicable: number;
    conflict: number;
    attention: number;
  };
}

export interface FieldAction {
  action:
    | "mark_reviewed"
    | "correct"
    | "mark_na"
    | "accept_derivation"
    | "reject_derivation"
    | "choose_source";
  value?: string;
  unit?: string;
  reason?: string;
  extracted_field_id?: string;
}

export interface ReviewEntry {
  [key: string]: unknown;
}

// ---- Vendors, offers, compliance ------------------------------------------

export interface Vendor {
  id: string;
  name: string;
}

export interface ClassificationCounts {
  compliant: number;
  deviating: number;
  unclear: number;
  missing: number;
}

export interface RunSummary {
  id: string;
  status: string;
  llm_mode: string;
  analysis_label: string;
  created_at: string;
  counts: ClassificationCounts;
}

export interface Offer {
  id: string;
  vendor_id: string;
  vendor_name: string;
  reference: string | null;
  status: string;
  mds_revision_id: string;
  mds_revision_label: string;
  created_at: string;
  document: DocumentItem | null;
  current_run: RunSummary | null;
}

export interface OfferDetail extends Offer {
  documents: DocumentItem[];
  extracted_fields: ExtractedField[];
}

export interface Evidence {
  quote: string;
  document_name: string | null;
  /** Engine SourceLocation (kind, sheet, cell, page, bbox, table/row/col/line index). */
  location: Partial<ContentLocation> & Record<string, unknown>;
  /** Human-readable locator added by the backend ("Sheet1!C14", "p.2 table 1 r3 c2"). */
  label: string | null;
}

export interface ComplianceCheck {
  check_id: string;
  field_key: string;
  classification: Classification;
  required_display: string | null;
  offered_display: string | null;
  explanation: string;
  method: string;
  evidence: Evidence[];
  /** Backend extension: check parameters (strings) used for the explanation. */
  details?: Record<string, unknown> | null;
}

export type DeviationSeverity = "minor" | "major" | "critical";

export interface Deviation {
  id: string;
  /** The backend sends a register number string such as "DEV-001". */
  number: string;
  vendor_name: string;
  offer_id: string;
  item_key: string;
  title: string;
  required_display: string | null;
  offered_display: string | null;
  description: string;
  proposed_severity: DeviationSeverity | null;
  severity: DeviationSeverity | null;
  severity_confirmed: boolean;
  confirmed_by_name: string | null;
  status: "open" | "withdrawn";
  engineer_comment: string | null;
}

/** PATCH /clarifications/{cid} returns only the question's own attributes. */
export type ClarificationPatchResult = Pick<Clarification, "id" | "text" | "needed" | "status">;

export interface ComplianceResult {
  id: string;
  item_key: string;
  title: string;
  order: number;
  system_classification: Classification;
  effective_classification: Classification;
  required_display: string | null;
  offered_display: string | null;
  explanation: string;
  rule_text: string | null;
  evidence: Evidence[];
  method: string;
  review_state: "unreviewed" | "confirmed" | "overridden";
  reviewed_by_name: string | null;
  override_reason: string | null;
  /** Backend extension: severity proposed from configuration for a Deviating item (DA-009). */
  proposed_severity?: DeviationSeverity | null;
  checks: ComplianceCheck[];
  clarification: { id: string; text: string; needed: boolean; status: string } | null;
  deviation: Deviation | null;
}

export interface Run extends RunSummary {
  vendor_name: string;
  offer_id: string;
  /** Backend extension: false for a run superseded by a newer run of the same offer. */
  is_current?: boolean;
  mds_revision_label: string;
  results: ComplianceResult[];
  not_checked: { field_key: string; display_name: string }[];
}

export type ClarificationStatus = "draft" | "issued" | "closed";

export interface Clarification {
  id: string;
  vendor_name: string;
  offer_id: string;
  item_key: string;
  title: string;
  classification: Classification;
  text: string;
  needed: boolean;
  status: ClarificationStatus;
}

// ---- TBE ---------------------------------------------------------------------

export interface TbeConfig {
  id: string;
  name: string;
  weights: { technical_compliance: string; deviation: string; completeness: string };
  severity_weights: { minor: string; major: string; critical: string };
  completeness_credit: { compliant: string; deviating: string; unclear: string; missing: string };
  assumption: string | null;
}

export interface TbeScore {
  vendor_name: string;
  offer_id: string;
  technical_compliance: string | null;
  deviation_score: string | null;
  completeness: string | null;
  total: string | null;
  evaluable: boolean;
  rank: number | null;
  explanation: string[];
  items: {
    item_key: string;
    title: string;
    classification: Classification;
    severity: DeviationSeverity | null;
  }[];
}

export interface Tbe {
  id: string;
  state: string;
  provisional: boolean;
  provisional_reasons: string[];
  configuration: TbeConfig;
  mds_revision_label: string;
  engineer_comments: string | null;
  technical_summary: string | null;
  submitted_by_name: string | null;
  /** Backend extension beyond api.md. */
  submitted_at?: string | null;
  approved_by_name: string | null;
  approved_at: string | null;
  scores: TbeScore[];
  formula_text: string[];
  /** Backend extension: "Technical evaluation only — not a commercial selection". */
  notice?: string;
}

// ---- Audit, comments, dashboard, system --------------------------------------

export interface AuditEntry {
  id: number;
  at: string;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  project_id: string | null;
  before: unknown;
  after: unknown;
  reason: string | null;
}

export interface AuditPage {
  total: number;
  items: AuditEntry[];
}

export interface AuditFilters {
  project_id?: string;
  entity_type?: string;
  entity_id?: string;
  limit: number;
  offset: number;
}

export interface Dashboard {
  active_projects: number;
  equipment_count: number;
  documents_processed: number;
  pending_approvals: {
    revision_id: string;
    equipment_tag: string;
    label: string;
    project_code: string;
    /** Backend extension beyond api.md: the equipment and what is waiting (MDS revision or TBE). */
    equipment_id?: string;
    kind?: "mds" | "tbe";
  }[];
  open_deviations: number;
  compliance_summary: ({ vendor: string; equipment_tag: string } & ClassificationCounts)[];
  recent_activity: AuditEntry[];
}

export interface SystemStatus {
  version: string;
  database: "sqlite" | "postgresql";
  schema_version: string;
  schema_label: string;
  llm: { mode: "ai" | "no_ai"; available: boolean; model: string | null; label: string };
}

/**
 * GET /system/config. The contract names its parts (field schema groups and fields, validation and
 * derivation rules, compliance items, demo assumptions, TBE default) but not every attribute, so the
 * nested records are typed loosely and rendered generically.
 */
export interface SystemConfig {
  /** The backend nests the field schema here; api.md lists groups/fields at the top level. */
  schema?: {
    label?: string;
    version?: string;
    groups?: { key: string; name: string; order?: number }[];
    fields?: Record<string, unknown>[];
  } | null;
  groups?: { key: string; name: string; order?: number }[];
  fields?: Record<string, unknown>[];
  validation_rules?: Record<string, unknown>[];
  derivation_rules?: Record<string, unknown>[];
  rules?: Record<string, unknown>[];
  compliance_items?: Record<string, unknown>[];
  demo_assumptions?: { code: string; text: string; where?: string | null }[];
  tbe_default?: Record<string, unknown> | null;
  [key: string]: unknown;
}

export interface CommentItem {
  id: string;
  entity_type: string;
  entity_id: string;
  body: string;
  author_name: string | null;
  created_at: string;
}

export interface ProblemDetails {
  type?: string;
  title?: string;
  status?: number;
  detail?: string;
  errors?: { loc: (string | number)[]; msg: string }[];
  blockers?: GateBlocker[];
}

// ---- Additions for the review / compliance / TBE pages (A5b) -------------------------------

/** One parsed cell of GET /documents/{did}/content (location mirrors the engine SourceLocation). */
export interface ContentLocation {
  kind: SourceKind;
  sheet: string | null;
  cell: string | null;
  page: number | null;
  bbox: [string, string, string, string] | null;
  table_index: number | null;
  row_index: number | null;
  col_index: number | null;
  line_index: number | null;
}

export interface ContentCell {
  text: string;
  location: ContentLocation;
  /** Human-readable locator added by the API ("Sheet1!C14", "p.2 table 1 r3 c2"). */
  label?: string;
}

export interface ContentRow {
  text: string;
  sheet: string | null;
  page: number | null;
  cells: ContentCell[];
}

/** GET /documents/{did}/content: the parsed row model used by the review screen grid. */
export interface DocumentContent {
  file_kind: "xlsx" | "pdf";
  sheets: string[];
  page_count: number | null;
  scanned_pages: number[];
  warnings?: string[];
  rows: ContentRow[];
}

/** GET /mds-revisions/{rid}/history entry (engineer reviews and approvals, oldest first). */
export interface MdsHistoryEntry {
  at: string | null;
  user_name: string | null;
  kind: "review" | "approval" | string;
  action: string;
  field_key: string | null;
  reason: string | null;
  before: unknown;
  after: unknown;
}

/** Kept for compatibility: `Revision` now carries the backend's extra attributes itself. */
export type RevisionDetail = Revision;

/** Kept for compatibility: `Tbe` now carries the backend's extra attributes itself. */
export type TbeDetail = Tbe;

export type TbeConfigBody = Omit<TbeConfig, "id" | "assumption">;
