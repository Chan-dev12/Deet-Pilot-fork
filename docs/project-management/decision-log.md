# Decision log

This is the **single source of truth** for design decisions, demo assumptions (DA) and open mentor questions (OQ).
Where any other document disagrees with this log, this log wins. That includes the archived design passes in
[`../design/`](../design/) and the original [build brief](../reference/build-brief.md).

Decisions were taken on 2026-12-08/09 while planning the MVP. To change one, add a new dated entry at the bottom;
do not rewrite history.

---

## 1. Architecture and technology decisions

| # | Decision | Why |
|---|---|---|
| D1 | **Shape.** Modular monolith. `backend/` is FastAPI; `frontend/` is a Vite SPA. Layers run **api → services → engines**. Engines are pure: they never import FastAPI or SQLAlchemy, and the LLM provider is injected. Domain configuration lives in `backend/config/**/*.yaml`. | A 4-person, 12-week team cannot afford service boundaries. Pure engines can be unit-tested and replayed. |
| D2 | **Python 3.12** in a venv at `backend/.venv` (`py -3.12 -m venv`), installed with pip (`pip install -e "backend[dev]"`). uv is optional. | uv is not installed on the dev machine; pip has no extra moving parts. |
| D3 | **Database.** Models use portable SQLAlchemy 2. The Alembic baseline runs on SQLite and PostgreSQL. **Default dev DB is SQLite** (`backend/var/datasheet_pilot.db`). PostgreSQL 17 is supported via `compose.yaml` + `DSP_DATABASE_URL`. Engineering numbers use the `DecimalText` column type: exact Decimal, stored as NUMERIC on Postgres and text on SQLite. Primary keys are UUIDs; `audit_logs` uses an integer id. | The Docker daemon is not running on the dev machine, so the MVP must start with zero setup. The brief's target, Postgres, stays supported. |
| D4 | **Numbers.** `Decimal` everywhere, sent as strings in the API. Originals are stored verbatim as text. Normalised values are stored at 12 significant digits, ROUND_HALF_EVEN. Display uses per-field precision, ROUND_HALF_UP. Floats are never used for engineering values. | Exact, reproducible results. |
| D5 | **Extraction.** A deterministic label/synonym matcher runs first over one row model (xlsx cells with A1 references and merged ranges; pdfplumber lines and tables with bounding boxes). The self-hosted LLM (Ollama, `format` = JSON Schema, temperature 0) is used only for fields still missing, and only when it is reachable. **Grounding check:** the quote must exist verbatim at the cited anchor, and the value must appear inside the quote; otherwise the value is rejected. The LLM returns strings only, never numbers, normalised values or confidence. When no LLM is available, one generic **pattern fallback** runs (regex/lexicon, no per-file logic), labelled **"Pattern check (no AI)"** and **"Rule-based extraction (no AI)"**. Replay or fake LLM providers exist only under `backend/tests/`. | "Numbers are checked by deterministic rules; the LLM reads only free-text clauses" (deck). Honest labelling. |
| D6 | **`extraction_method` values:** `excel_cell`, `pdf_table_cell`, `pdf_text_line`, `llm_structured`, `pattern_fallback`, `rule_derivation`, `manual_entry`. Reserved for later: `ocr_text`, `docling_table_cell`. | One enum across the backend, UI and exports. |
| D7 | **Confidence** comes from a deterministic factor model, `config/extraction/confidence.yaml`. It is the method base × label match × layout × value × unit × origin × grounding, plus an agreement bonus. The factor breakdown is stored. The low-confidence threshold is 0.80 (DA-006). It is never random. | Explainable, reproducible, calibratable later. |
| D8 | **Conflicts.** Two values agree when their stated-precision intervals overlap after normalisation (DA-008). Conflicts are **never auto-resolved**: they become `field_conflicts` rows that an engineer resolves with a reason. | Brief: never silently choose between sources. |
| D9 | **Units.** Pint `UnitRegistry(non_int_type=Decimal)` plus `config/units/aliases.yaml`. `pressure_basis` (gauge / absolute / differential / unspecified) is stored as stated. Conversion within the same basis is a pure factor. Changing basis needs a configured atmospheric reference; none is configured, so the comparison is *not evaluable*. These are **ambiguous and not converted**: bare `bar` or `psi` on a gauge or absolute field, bare `gpm`, and bare `HP` without a project unit policy. The demo project sets `hp_means: mechanical` (DA-015). Every conversion stores a conversion record (method, factor, Pint version). | Brief: do not convert when the unit or basis is ambiguous. |
| D10 | **Rules.** Rules are YAML, one approval status per rule: `system_check`, `demo_assumption`, `mentor_approved` or `proposed`. `proposed` rules do not execute. ID prefixes: `VAL-*` validation, `DRV-*` derivation, `CMP-*` compliance check, `CLR-*` clarification template. Severities: `error` (blocks approval), `warning`, `info`. **Derivations only propose values; the engineer must accept them.** `DRV-FLOW-001` turns 528 USgpm → 119.92 m³/h → **120 m³/h** (0 dp, ROUND_HALF_UP, DA-001). | No invented engineering requirements; the engineer stays the approver. |
| D11 | **MDS lifecycle.** One MDS per equipment tag. Revision states: `draft → in_review → approved → superseded` (plus `discarded`). Labels: "Draft N" and "Revision N (Engineer Approved)". Approved revisions are immutable, enforced by the service layer and an ORM guard. Each revision stores a content sha256. An explicit **Issue for enquiry** action is the only way to get an export without the DRAFT watermark. Vendor offers and compliance need an approved revision. | Brief: only an approved MDS is the baseline. |
| D12 | **Approval gate** (server-side, one transaction). All of the following must hold:<br>• every required field is populated, or marked N/A with a reason;<br>• no conflict is unresolved;<br>• every attention flag (low confidence, demo assumption) has been reviewed;<br>• every derivation has been accepted or rejected;<br>• no error-severity rule result is open;<br>• the approver is not the submitter;<br>• the content hash matches what the approver saw. | Accountability. |
| D13 | **Compliance tables.** `compliance_runs` = one offer checked against one approved revision. `compliance_results` = **one row per requirement item (a deck row)**, with effective class, review state and overrides. `compliance_checks` = atomic per-field checks. Only **active** checks run; in the demo these are the five deck items (DA-005). Every other field is listed as "Not checked: no approved check configured". | The deck's matrix rows are the unit of evaluation; nothing invented. |
| D14 | **Compliance decision tree** (engines pass §7.1, R0–R6, with these changes):<br>• Numeric checks are deterministic and final. The LLM can never produce COMPLIANT or DEVIATING for numeric or ratio checks.<br>• For codes and materials taken from text, the **hedge/negation lexicon** runs first. "or equivalent / or equal / alternative / to suit / subject to / optional" gives UNCLEAR. "not included / excluded / not offered / by others" gives DEVIATING. The final result is the more conservative of the deterministic and LLM results.<br>• Evidence retrieval requires **subject and attribute keywords to co-occur**, so "Casing design: radially split" is not casing-material evidence.<br>• MISSING only when there is no evidence. Vague wording gives UNCLEAR.<br>• An item's result is the worst of its checks (DEVIATING > MISSING > UNCLEAR > COMPLIANT).<br>• An override needs a reason of at least 10 characters and is recorded against the engineer. Engineers can **confirm** results. | Ambiguity → UNCLEAR; the LLM never overrides numbers. |
| D15 | **Deviations and clarifications.** Every DEVIATING item auto-creates a deviation record; an override away from DEVIATING sets it to `withdrawn` (kept). Severity is *proposed* from config (DA-009) and confirmed by an engineer. Clarifications are **template-only**: no LLM rephrasing. Requirement values are printed at the approved MDS value's precision with display units `m³/h` and `bar g`, so the deck sentences are reproduced exactly. | Grounded questions, exact deck wording. |
| D16 | **TBE scoring** (engines pass §10).<br>• Item-level scores: TC = 100·Σw·[COMPLIANT]/W, DS = 100·(1 − Σ(DEVIATING) w·sev/W), CO = 100·Σw·credit/W, TOTAL = Σ weight·score / 100.<br>• Weights 50/30/20 are editable and must sum to 100.<br>• Severity weights: critical 1.0, major 0.6, minor 0.3. Completeness credit: COMPLIANT 1, DEVIATING 1, UNCLEAR 0.5, MISSING 0 (DA-010).<br>• If W = 0 the score is *not evaluable*.<br>• Scores are **Provisional and never ranked** until every result and every deviation severity is confirmed.<br>• A TBE is submitted and then approved.<br>• The report has these sections: vendor comparison, compliance summary, major deviations, missing information, clarifications, configurable scores, technical evaluation summary, engineer comments, final approval status. It states "Technical evaluation only — not a commercial selection". | Explained, auditable, no ranking on invented or unconfirmed data. |
| D17 | **Exports** use openpyxl and ReportLab:<br>• MDS as xlsx and pdf, with a validation sheet/section<br>• compliance matrix xlsx<br>• clarifications xlsx<br>• deviation register xlsx<br>• TBE as xlsx and pdf<br>Drafts carry the watermark "DRAFT – NOT FOR VENDOR RELEASE". The built-in template is labelled "DEMONSTRATION TEMPLATE – not an industry-approved standard". | WeasyPrint needs GTK on Windows. |
| D18 | **Auth.** Local users with stdlib PBKDF2-SHA256 password hashes. The session uses an opaque token in an HttpOnly, SameSite=Strict cookie, stored hashed. Users are created by `python -m app.cli create-user`; there are no default passwords. Global roles: `viewer`, `engineer`, `approver`, `admin`. Per-project roles are post-MVP. | Minimal and accountable. |
| D19 | **Audit.** Services write to `audit_logs` in the same transaction as the change. An ORM guard blocks UPDATE and DELETE on audit rows. A test asserts that every mutating route writes an audit row. Postgres triggers and a hash chain are post-MVP. | Brief: all corrections, overrides, approvals and scores are auditable. |
| D20 | **Storage.** Blobs are content-addressed (sha256) under `DSP_STORAGE_DIR` (default `backend/var/storage`) and served only through authenticated streaming endpoints. Uploads are checked for magic bytes, macros and encryption, with a 50 MB limit. Replace and delete are soft and need a reason. | No public URLs. |
| D21 | **Frontend.** React 19, TypeScript strict, Vite, Tailwind v4 (CSS-first), React Router 7, TanStack Query and lucide icons. UI primitives are hand-rolled in shadcn/ui style; the shadcn CLI can be adopted later. All 13 navigation sections work. The review screen shows the Excel grid with the source cell highlighted; for PDFs it shows the browser PDF viewer at the cited page, with the quote and bounding box. Status always shows icon and text. No fake data, no placeholder buttons. | Brief UI requirements within MVP time. |
| D22 | **Names.** See section 4. | One vocabulary. |
| D23 | **Docs.** `docs/` is committed. `docs/private/` is git-ignored (`docs/private/*` plus `!docs/private/README.md`) and holds the proposal deck. The brief is archived verbatim at `docs/reference/build-brief.md`. `AGENTS.md` is canonical; `CLAUDE.md` only imports it. | User choice, 2026-12-08. |
| D24 | **LLM hosts.** Only `localhost`, `127.0.0.1` and `host.docker.internal` are allowed (egress guard, which fails closed). A rented GPU is reached only through an SSH tunnel to localhost. | Ollama has no auth or TLS. |
| D25 | **Jobs.** Long work (extraction, compliance) is recorded in `processing_jobs` and run by an in-process background runner. The UI polls for status. `DSP_JOBS_INLINE=true` in tests. A separate worker process is post-MVP. | The brief's "document extraction jobs", kept simple. |

## 2. MVP deferrals

Each deferral is a brief requirement and needs mentor agreement (OQ-29). Each is shown in [`status.md`](status.md).

- Scanned-PDF OCR (RapidOCR is planned). In the MVP, pages without a text layer are detected and flagged "OCR not available in MVP".
- Docling layout parsing (optional extra; kept only if the evaluation shows a gain, OQ-28).
- `.xls` (legacy Excel) input. In the MVP these uploads are rejected with a clear message.
- Filling an uploaded customer MDS template through a cell mapping. The MVP uses the labelled built-in demo template.
- Worker process, Postgres triggers and grants, hash-chained audit, per-project roles, password re-entry at approval.
- Evaluation harness with measured POC metrics, held-out data split, Playwright tests, time study.
- Highlighted bounding boxes inside the PDF viewer. The MVP opens the cited page and shows the quote and bounding box beside it.

## 3. Registers

### 3.1 Demo assumptions (labelled in the UI and in exports, editable)

| Code | Assumption | Where |
|---|---|---|
| DA-001 | The MDS rounds rated flow to 0 dp, ROUND_HALF_UP (`DRV-FLOW-001`): 528 USgpm → 119.92 m³/h → 120 m³/h. The engineer accepts the proposal. | `config/rules/derivation.yaml` |
| DA-002 | P-101 casing material requirement is "ASTM A216 Gr. WCB". It is carried in the synthetic `MaterialSpec_P-101.pdf` page headed "DEMONSTRATION ASSUMPTION DA-002", so it is extracted with a real source link. The system never auto-fills it. | demo data |
| DA-003 | Hydrotest check: either a stated factor, or test pressure ÷ vendor-stated casing MAWP (same pressure basis), must be ≥ the required factor of 1.5. | `config/compliance/items.yaml` |
| DA-004 | Deck-row tolerances: flow offered ≥ required, with 0 % tolerance. Motor kW must be equal. IP code must match exactly. | `config/compliance/items.yaml` |
| DA-005 | Only the five deck checks are active. Every other field is "not checked". | `config/compliance/items.yaml` |
| DA-006 | Confidence factors v1 and low-confidence threshold 0.80. | `config/extraction/confidence.yaml` |
| DA-007 | List of fields required for approval. | field schema `required: true` |
| DA-008 | Value-agreement rule: stated-precision intervals must overlap, with no extra tolerance. | `engines/extraction/detection.py` |
| DA-009 | Deviation severity scale is minor / major / critical. Proposed defaults: flow, seal, casing and hydrotest are major; motor is minor. | `config/compliance/items.yaml` |
| DA-010 | TBE weights 50/30/20 (deck example). Severity weights 1.0/0.6/0.3. Completeness credit for UNCLEAR is 0.5 and for MISSING is 0. Item importance is 1. | `config/tbe/default.yaml` |
| DA-011 | All synthetic P-101 process values not given in the deck. | demo data |
| DA-012 | `VAL-DP-001`: design pressure ≥ rated discharge pressure (same basis). | `config/rules/validation.yaml` |
| DA-013 | `VAL-TEMP-001`: maximum operating temperature ≤ design temperature. | `config/rules/validation.yaml` |
| DA-014 | Display precision for each field. | field schema |
| DA-015 | Unit policy. Bare gpm, bare HP and unstated pressure basis are ambiguous. No atmospheric reference is configured. The demo project sets `hp_means: mechanical`. | `config/units/aliases.yaml`, project settings |
| DA-016 | Blanket "fully compliant" statements are not accepted as evidence for an item. | `config/compliance/phrases.yaml` |
| DA-017 | Hedge, negation, vague-phrase and special-token lexicons. | `config/compliance/phrases.yaml` |

### 3.2 Open questions for the mentor

| Code | Question | Linked DA |
|---|---|---|
| OQ-01 | Agree the POC metric targets and how field accuracy is matched. | – |
| OQ-02 | MDS rounding of converted values: half-up or ceiling, and for which fields? | DA-001 |
| OQ-03 | Casing material requirement, approved-materials list, and accepted grade equivalences. | DA-002 |
| OQ-04 | Hydrotest: which MAWP is the reference (the vendor's, or the MDS design pressure), and what tolerance applies? | DA-003 |
| OQ-05 | Numeric tolerances for each field. | DA-004, DA-005 |
| OQ-06 | Motor: must kW match exactly, or is ≥ acceptable? Is a higher IP rating acceptable? | DA-004 |
| OQ-07 | Which fields must be filled before approval, and do warnings block approval? | DA-007 |
| OQ-08 | Severity scale and defaults. Do accepted deviations still reduce the score? | DA-009 |
| OQ-09 | TBE formulas, severity weights and the credit given for UNCLEAR. | DA-010 |
| OQ-10 | Which API 610 / API 682 / ASME B73.1 rule summaries (MRS) are in scope? | – |
| OQ-11 | Will an approved MDS template be supplied? | – |
| OQ-12 | Low-confidence threshold. Must every OCR-derived value be verified individually? | DA-006 |
| OQ-13 | Unit conventions: bare gpm, bare HP, unstated pressure basis, atmospheric reference. | DA-015 |
| OQ-14 | Which operating pressure and temperature apply in `VAL-DP-001` and `VAL-TEMP-001`? | DA-012, DA-013 |
| OQ-15 | Does a team-controlled rented GPU VM count as "self-hosted"? | – |
| OQ-16 | Is Ollama's native JSON-schema constrained decoding acceptable in place of the Outlines library named in the deck? | – |
| OQ-17 | Is an independent approver (separation of duties) required for both the MDS and the TBE? | – |
| OQ-18 | May derivation rules fill MDS fields, or only cross-check them? | DA-001 |
| OQ-19 | Is the clarification response lifecycle (issued, answered, closed) in POC scope? | – |
| OQ-20 | Should the deviation register hold only Deviating items, as the deck shows? | – |
| OQ-21 | Can a blanket "fully compliant" statement count as evidence? | DA-016 |
| OQ-22 | Combined seal plans: must the plan set match exactly, or is a subset acceptable? | – |
| OQ-23 | NPSH margin and minimum-flow values, so the proposed rules can be activated. | – |
| OQ-24 | Plausibility ranges for SG and viscosity, used to detect unit swaps. | – |
| OQ-25 | Who labels the gold data independently, and who takes part in the time study? | – |
| OQ-26 | Can the mentor supply at least two sanitised real-format PDS? | – |
| OQ-27 | Are performance-curve key values entered by the engineer with a page reference acceptable? | – |
| OQ-28 | Is Docling acceptable as optional, kept only if the evaluation shows a gain? | – |
| OQ-29 | Are the MVP format deferrals (OCR, `.xls`, uploaded templates) acceptable for the first demo? | – |
| OQ-30 | Should a submitted TBE be returnable to draft (by whom, with what reason) when the compliance data changes after submission? Today a stale submitted TBE cannot be approved and cannot be recalculated (D33). | – |

## 4. Naming table (use exactly these names)

| Concept | Name |
|---|---|
| Field schema file | `backend/config/field_schema/centrifugal_pump.v1.yaml` (`version: 1.0.0`) |
| Field groups (11) | `general_information`, `operating_conditions`, `hydraulic_performance`, `design_conditions`, `mechanical_construction`, `materials_of_construction`, `shaft_sealing`, `bearings_and_lubrication`, `driver_and_motor`, `testing_and_inspection`, `documentation_requirements` |
| Deck fields | `rated_flow`, `seal_plan`, `casing_material`, `hydrotest_requirement`, `motor_rated_power`, `motor_enclosure_ip` |
| Vendor-only hydrotest fields | `hydrotest_pressure`, `casing_mawp` |
| Extracted-field attributes (brief) | `field_key`, `display_name`, `original_value`, `original_unit`, `normalised_value`, `normalised_unit`, `source_document_id`, `source_location`, `extraction_method`, `confidence`, `status`, `conflict` |
| Tables | `users`, `user_sessions`, `projects`, `equipment`, `documents`, `processing_jobs`, `source_references`, `extracted_fields`, `vendor_extracted_fields`, `field_conflicts`, `engineering_rules`, `validation_results`, `mds_documents`, `mds_revisions`, `mds_field_values`, `engineer_reviews`, `approvals`, `comments`, `vendors`, `vendor_offers`, `compliance_runs`, `compliance_results`, `compliance_checks`, `compliance_overrides`, `clarification_questions`, `deviation_records`, `tbe_configurations`, `tbe_evaluations`, `tbe_scores`, `tbe_score_overrides`, `audit_logs`, `exports` |
| Classifications | `compliant`, `deviating`, `unclear`, `missing` (displayed as Compliant / Deviating / Unclear / Missing) |
| API | `/api/v1/...`, errors returned as RFC 9457 `application/problem+json` |
| Env vars | prefix `DSP_` (see `.env.example`) |

## 5. Worked-example anchors (asserted by tests)

- 528 USgpm × 0.22712470704 = 119.921845317 m³/h. Proposed MDS value: **120 m³/h** (DA-001).
- Vendor A offers 115 m³/h: (120 − 115)/120 = 4.1667 %. The explanation reads **"Vendor flow is 4.17% below the required rated flow"** and the matrix shows "Rule: offered ≥ required (4.2% short)".
- Vendor A results:

  | Requirement | Result | Clarification |
  |---|---|---|
  | Rated flow | Deviating | "Please confirm 120 m³/h at rated head or submit a revised performance curve." |
  | Seal | Deviating | "Please confirm Plan 53B can be supplied, or justify Plan 53A." |
  | Casing | Missing | "Please state the casing material and grade offered." |
  | Hydrotest | Unclear | "Please state the hydrotest pressure in bar g." |
  | Motor | Compliant | "No clarification needed." |

- TBE totals with the default configuration: **A 46.80**, **B 88.20**, **C 74.40**, **D 64.00**.
- Golden conversions:
  - 10 bar g = 145.037737730 psig
  - 40 °C = 104 °F
  - 30 kW = 40.2306627 hp (mechanical, policy set)
  - 2 in = 50.8 mm
  - 85 m = 278.871391 ft

## 5a. Build-time decisions (2026-12-09)

These are refinements made while the MVP was implemented. Each one follows the principles above and is covered by
tests.

| # | Decision | Where |
|---|---|---|
| D26 | **Hedged numbers give Unclear.** A hedge in the evidence ("approx.", "about", "~") gives **Unclear**, even when the number alone would compare as Deviating. An exclusion phrase ("not included", "by others") gives **Deviating**. This applies to numeric, code and material checks (DA-017). | `config/compliance/phrases.yaml`, `engines/compliance/lexicon.py` |
| D27 | **Stated-precision guard.** If the vendor states a value in a different unit, and the requirement lies within the stated precision of the converted value, the result is **Unclear** and not Deviating. For example, a vendor quoting "528 USgpm" (119.92 m³/h) against an approved 120 m³/h. | `engines/compliance/numeric.py` |
| D28 | **Parsing a number from text.** Number parsing is boundary-aware, so "2950 rpm" stays 2950 and "P-101" gives no number. Only configured qualifier words may come before a number ("approx.", "max."). Anything else, such as "see note 3" or "≤ 16", is `not_numeric` and goes to review. | `engines/units/parsing.py`, `config/extraction/matching.yaml` |
| D29 | **Labels shared by two fields.** When one label belongs to two fields (e.g. "Hydrostatic test pressure" for `hydrotest_requirement` and `hydrotest_pressure`), the field whose value parses cleanly wins. If both parse, both are kept and flagged for review. | `engines/extraction/matcher.py` |
| D30 | **Dimension mismatch.** `cSt` is a recognised alias. On a dynamic-viscosity field it is `incompatible` and is not converted, because there is no density-based conversion (DA-015). | `config/units/aliases.yaml` |
| D31 | **The LLM in compliance is advisory.** For the five active checks (all numeric, code, material or expression checks) an LLM answer is recorded but can never change the deterministic result. There is no free-text-only check method yet. | `engines/compliance/evaluate.py` |
| D32 | **Template-only clarifications.** Clarifications include an explicit-exclusion template and generic fallbacks (`CLR-GEN-*`) for items without a specific template. Requirement values print at the approved MDS precision. | `config/clarifications/templates.yaml` |
| D33 | **TBE submit and approval re-check the data.** A provisional TBE cannot be submitted (409 `PROVISIONAL`). At approval the scores are re-evaluated from the current compliance data, and approval is refused if the TBE is now provisional or if anything changed since submission (409 `STALE`). This tightens P13; it does not change who may submit or approve. A submitted TBE cannot yet be returned to draft (OQ-30). | `services/tbe.py` |
| D34 | **Disagreeing offer evidence gives Unclear.** When the offer states different values for one checked field (two flows, two seal plans, two grades, two test pressures or MAWPs), or a single statement holds several values (extraction flag `multiple_values`), the result is **Unclear** and no value is picked. A stated hydrotest factor and a computed test-pressure / MAWP ratio that disagree also give **Unclear**. Grade-like text that is not a listed alias ("A216 WCC" next to "WCB") gives **Unclear**; the patterns only recognise grade-like text and assert no equivalence. This applies P3 and P4 to vendor offers (review R1–R3). | `engines/compliance/*.py`, `config/compliance/materials.yaml` |
| D35 | **One port for the prototype.** When `frontend/dist` holds a build, the API process also serves it at `/` (client routes fall back to `index.html`). `/api/*`, `/docs` and `/openapi.json` are never shadowed, and only files inside the build folder are served. Uploaded documents stay behind the authenticated endpoints. `npm run dev` on :5173 is unchanged. `DSP_SERVE_FRONTEND=false` turns it off; tests turn it off by default. | `app/spa.py`, `app/settings.py` |
| D36 | **One-step demo setup, still no default passwords.** `python -m app.cli setup-demo` runs `init-db`, creates `eng1` (engineer) and `appr1` (approver) and the empty DSP-DEMO project. The password is passed, prompted or read from `DSP_NEW_PASSWORD`, never built in. Re-running leaves existing users and their passwords unchanged. No documents or results are created (P11). `scripts/demo.sh` wraps install, build, setup and start. | `app/cli.py`, `scripts/demo.sh` |
| D37 | **Approval state is never served stale.** Engineer and approver work in different windows, so the UI re-reads data when its window regains focus, and re-reads the MDS approval state on every page visit (it gates vendor offers and the TBE). Before this, an engineer's open tab could keep vendor upload disabled after the approver had approved. Display only: server-side gates are unchanged. | `frontend/src/main.tsx`, `frontend/src/api/hooks/mds.ts` |

## 6. Change history

| Date | Change |
|---|---|
| 2026-12-08 | Initial planning decisions (three design passes + coverage review). |
| 2026-12-09 | The user chose MVP-first. D2, D3, D18, D19, D21 and D25 were simplified for the MVP, and the deferrals were listed. |
| 2026-12-09 | MVP implemented. D26–D32 were recorded from the build. |
| 2026-12-09 | Review pass: D33 (TBE re-check at submit and approval) and OQ-30 added. |
| 2026-12-09 | Review fixes R1–R4 and R9 landed; D34 recorded. |
| 2026-12-14 | Usable-prototype pass: first browser walkthrough of all 17 steps, UI fixes, D35–D37, browser end-to-end test. |
