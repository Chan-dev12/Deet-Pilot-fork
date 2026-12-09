# Data model (MVP, Alembic baseline `0001`)

The model has 32 tables. Primary keys are UUID strings, except `audit_logs`, which uses an integer.
- Engineering numbers use `DecimalText` (exact: NUMERIC on PostgreSQL, canonical text on SQLite).
- Datetimes are timezone-aware UTC.

Models are in `backend/app/models/`. The migration is `backend/alembic/versions/0001_baseline.py`.

```mermaid
erDiagram
  projects ||--o{ equipment : has
  projects ||--o{ documents : stores
  equipment ||--o{ documents : "PDS / specs"
  documents ||--o{ source_references : "cells / lines"
  source_references ||--o{ extracted_fields : locates
  equipment ||--o{ extracted_fields : has
  equipment ||--o{ field_conflicts : has
  equipment ||--|| mds_documents : has
  mds_documents ||--o{ mds_revisions : versions
  mds_revisions ||--o{ mds_field_values : contains
  mds_revisions ||--o{ validation_results : checked_by
  mds_revisions ||--o{ engineer_reviews : reviewed_in
  equipment ||--o{ vendor_offers : receives
  vendors ||--o{ vendor_offers : submits
  vendor_offers }o--|| mds_revisions : "pinned to approved"
  vendor_offers ||--o{ vendor_extracted_fields : has
  vendor_offers ||--o{ compliance_runs : evaluated_by
  compliance_runs ||--o{ compliance_results : "one per item"
  compliance_results ||--o{ compliance_checks : "atomic checks"
  compliance_results ||--o{ compliance_overrides : overridden_by
  compliance_results ||--|| clarification_questions : asks
  compliance_results ||--o| deviation_records : "if deviating"
  equipment ||--o{ tbe_evaluations : has
  tbe_configurations ||--o{ tbe_evaluations : parameterises
  tbe_evaluations ||--o{ tbe_scores : "one per offer"
```

## Tables by area

| Area | Tables | Notes |
|---|---|---|
| Identity | `users`, `user_sessions` | Global role. Session token stored as sha256. |
| Projects | `projects`, `equipment` | `projects.settings` holds the unit policy, e.g. `hp_means` (DA-015). |
| Documents | `documents`, `processing_jobs`, `source_references` | A document is soft-removed with a reason. A source reference stores the kind, sheet/cell or page/table/row/line, the bbox, a human `label` and the verbatim `quote`. |
| Extraction | `extracted_fields`, `vendor_extracted_fields`, `field_conflicts` | Uses the brief's attribute names (`original_value`, `original_unit`, `normalised_value`, `normalised_unit`, `source_document_id`, `source_location`, `extraction_method`, `confidence`, `status`, `conflict`). `conversion` stores the full normalisation record: the factor, the Pint version, and the stated decimals used for agreement intervals. |
| MDS | `mds_documents`, `mds_revisions`, `mds_field_values`, `validation_results`, `engineer_reviews`, `approvals` | One MDS per tag. Revision states are `draft`, `in_review`, `approved`, `superseded` and `discarded`. Field values keep the source link, attention reasons, review flag, N/A or manual reason and the derivation decision. |
| Rules | `engineering_rules` | A catalogue mirrored from the YAML config by `init-db`. The engines read the YAML. |
| Vendor side | `vendors`, `vendor_offers`, `compliance_runs`, `compliance_results`, `compliance_checks`, `compliance_overrides`, `clarification_questions`, `deviation_records` | A new run makes older runs `is_current = false`. A result has a system and an effective classification, plus a review state. A deviation has proposed and confirmed severity, and a status of `open` or `withdrawn`. |
| TBE | `tbe_configurations`, `tbe_evaluations`, `tbe_scores`, `tbe_score_overrides` | Weights are stored as strings and validated by the engine. `tbe_scores.rank` is set only when the evaluation is not provisional. |
| Cross-cutting | `audit_logs`, `comments`, `exports` | `audit_logs` is append-only. `exports` records every generated file: its sha256, whether it is watermarked, and who generated it. |

## Integrity rules

- **Append-only audit.** An ORM `before_flush` guard raises `ImmutableError` on UPDATE or DELETE of `audit_logs`.
  This is tested in `tests/integration/test_guards.py`.
- **Immutable approved MDS.** Once a revision is `approved`, only `state` (to `superseded`) and the issue fields can
  change. `mds_field_values` can change only while their revision is a `draft`. Revisions and values are never
  deleted.
- **Approval.** The gate is checked server-side. The approver must differ from the submitter. The content sha256
  must match what the approver loaded.
- **Originals.** `extracted_fields` rows are never edited. Re-extraction marks the old rows `superseded`. Engineer
  corrections go into `mds_field_values` as `manual_entry`, with a reason, and the before/after values are kept in
  `engineer_reviews`.
