<!--
Provenance: original build brief pasted by the team lead on 2026-12-08 (generated with ChatGPT from the
Techgium proposal deck). Archived VERBATIM below this comment - do not edit. Where the brief and later
decisions differ, docs/project-management/decision-log.md records the decision and its reason.
-->

# PROJECT: DataSheet Pilot
## Build a Working Engineering Datasheet Automation & Technical Bid Evaluation Platform

You are acting as a senior full-stack engineer, AI/ML engineer, software architect and UI/UX designer.

Your task is to design and build a functional prototype of **DataSheet Pilot**, an AI-assisted engineering document processing and technical bid evaluation platform.

This is an engineering automation product, NOT a generic chatbot, PDF converter or simple CRUD dashboard.

The goal is to automate the workflow between Process Data Sheets (PDS), Mechanical Data Sheets (MDS), vendor offers and Technical Bid Evaluations (TBE), while preserving engineering accuracy, traceability and human accountability.

The prototype must be functional, demonstrate the complete workflow and have a professional industrial engineering interface.

---

# 1. UNDERSTAND THE PROBLEM

In industrial procurement, before purchasing equipment such as centrifugal pumps, engineers manually:

1. Read Process Data Sheets (PDS).
2. Extract engineering parameters.
3. Convert the PDS into a Mechanical Data Sheet (MDS).
4. Send the approved MDS to vendors.
5. Receive vendor technical offers.
6. Compare each vendor offer against the MDS and project requirements.
7. Identify deviations and missing information.
8. Prepare clarification questions.
9. Prepare a Technical Bid Evaluation (TBE).

This process is time-consuming and prone to:

- Missed engineering parameters.
- Incorrect unit conversions.
- Material and code mismatches.
- Conflicting values across documents.
- Inconsistent vendor comparisons.
- Poor traceability.
- Unexplained deviations and decisions.

DataSheet Pilot must address these problems.

## Core product principles

- Every extracted engineering value must have a source reference.
- Numerical engineering decisions must use deterministic Python rules, not LLM guesses.
- LLMs are used for structured extraction and interpretation of free-text clauses only.
- Uncertain information must be marked Unclear rather than guessed.
- Every populated MDS field must retain its provenance.
- Engineers must review and approve generated MDS documents.
- No MDS is considered approved or ready for vendor release without engineer approval.
- All corrections, overrides, approvals and evaluation scores must be auditable.
- Vendor data and project documents must not be sent to third-party LLM APIs.
- The initial equipment scope is strictly centrifugal pumps.

# 2. TECHNOLOGY STACK

Use the following architecture unless the existing repository has a compelling technical reason to retain an alternative. Inspect the repository before making architectural decisions.

## Backend

- Python
- FastAPI
- PostgreSQL
- SQLAlchemy
- Alembic for migrations
- Pydantic for validation

## Document ingestion

- Docling: PDF layout and table extraction.
- pdfplumber: PDF text and table extraction.
- openpyxl: Excel workbook and cell extraction.
- OCR support for scanned PDFs through Docling or an appropriate local OCR pipeline.

## AI / LLM

- Self-hosted open-source LLM.
- Ollama-compatible local model integration as an initial development option.
- Outlines or equivalent constrained structured generation for JSON schema enforcement.
- Create a model-provider abstraction so the model can be changed without rewriting the application.

The LLM must not independently calculate or approve engineering numbers.

If a local model is unavailable, implement a clearly labelled development/demo extraction adapter. Never present mocked extraction as genuine AI extraction.

## Engineering validation

- Pint for physical unit conversion.
- Python deterministic rules engine.
- Configurable validation rules for centrifugal pumps.

## Frontend

- React
- TypeScript
- Vite
- Tailwind CSS
- A suitable component library such as shadcn/ui.
- React Router.
- A charting library if required for evaluation analytics.

## Infrastructure

- Docker Compose for local development.
- PostgreSQL database.
- Persistent document storage.
- Environment variables for configuration and secrets.

Keep the architecture modular and avoid unnecessary microservices.

# 3. COMPLETE APPLICATION WORKFLOW

Implement the following five major stages.

## MODULE 1: PROJECT MANAGEMENT & PDS INGESTION

Create a project-based workspace.

Users should be able to:

- Create a project.
- Provide project name and reference number.
- Select equipment category (initially centrifugal pump only).
- Create equipment tags (e.g. P-101).
- Upload Process Data Sheets.
- Upload project specifications.
- Upload client requirements.
- Upload material specifications.
- Upload approved MDS templates.
- View previously uploaded documents.
- Delete or replace documents with appropriate audit logging.

### Supported formats

- XLSX
- XLS
- PDF
- Text-based PDF
- Scanned PDF with OCR

The system should retain document metadata and original files.

### Extraction engine

Build a document processing pipeline.

For Excel:
- Read worksheets.
- Extract cell values.
- Identify headers and tables.
- Preserve sheet names and cell coordinates.
- Preserve original units.
- Capture source references such as Sheet1!C14.

For PDF:
- Extract text and tables.
- Identify page numbers.
- Preserve table and section information where possible.
- Capture source references such as Page 3, Table 2, Row 4.
- Use OCR for scanned PDFs.
- Assign lower confidence to OCR-derived values where appropriate.

### Schema-guided extraction

Create a structured centrifugal pump field schema.

Initial field groups should include:

1. General information.
2. Operating conditions.
3. Hydraulic performance.
4. Design conditions.
5. Mechanical construction.
6. Materials of construction.
7. Shaft sealing.
8. Bearings and lubrication.
9. Driver and motor.
10. Testing and inspection.
11. Documentation requirements.

Include relevant fields such as:

- Equipment tag.
- Pump type.
- Rated flow.
- Suction pressure.
- Discharge pressure.
- Differential head.
- Operating temperature.
- Design pressure.
- Design temperature.
- Fluid properties.
- Specific gravity.
- Viscosity.
- Casing material and grade.
- Impeller material.
- Shaft material.
- Mechanical seal arrangement.
- API 682 seal plan.
- Motor power.
- Motor voltage.
- Motor frequency.
- Motor enclosure protection.
- Hydrotest requirements.

Treat this as an initial configurable schema, not a claim that these fields represent every possible pump specification.

Every extracted field must contain:

{
  "field_key": "rated_flow",
  "display_name": "Rated Flow",
  "original_value": 528,
  "original_unit": "USgpm",
  "normalised_value": 120,
  "normalised_unit": "m3/h",
  "source_document_id": "...",
  "source_location": "Sheet1!C14",
  "extraction_method": "excel_cell",
  "confidence": 0.94,
  "status": "pending_review",
  "conflict": false
}

This is an illustrative schema. Adapt types and precision appropriately.

### Missing and conflicting information

The extraction system must identify:

- Missing required fields.
- Multiple values for the same parameter.
- Conflicting values between documents.
- Invalid or unrecognised units.
- Low-confidence extraction.
- Unsupported values.

Never silently choose between conflicting sources.

Show the original values and source references so engineers can resolve them.

## MODULE 2: ENGINEERING RULES & MDS GENERATION

Create an engineering rules engine that derives and validates MDS values.

### Unit normalisation

Use Pint.

Support engineering conversions including:

- m3/h ↔ USgpm.
- bar(g) ↔ psig.
- °C ↔ °F.
- kW ↔ HP.
- mm ↔ inch.
- Other relevant physical quantities required by the pump schema.

Important:
- Preserve the original value and unit.
- Store the normalised value and unit separately.
- Never overwrite the original source data.
- Distinguish gauge pressure from absolute pressure.
- Reject incompatible dimensions.
- Handle precision and rounding explicitly.
- Record the conversion method.

Do not blindly convert values when the source unit or measurement basis is ambiguous.

### Engineering rules

Implement a configurable rule system.

Examples:
- Required fields must be populated.
- Rated flow must be a valid positive quantity.
- Design pressure must be greater than or equal to the applicable operating pressure, where the engineering rule and assumptions specify this.
- Operating temperature must be within configured design limits.
- Material specifications must match approved project requirements.
- Required seal-plan specifications must be identified.
- Motor ratings must be checked against configured requirements.

These are example validation rules. Do not invent universal engineering requirements. Rules requiring engineering judgment must be configured or approved by the mentor.

Every rule should have:
- Rule ID.
- Rule name.
- Description.
- Applicable field.
- Validation logic.
- Severity.
- Expected result.
- Actual result.
- Explanation.
- Source or approved rule reference.

### MDS generation

Generate an MDS using an approved, uploaded template.

Support an initial standard template if no external template has been supplied, but clearly label it as a demonstration template, not an industry-approved standard.

The system should:
- Populate available fields.
- Leave unavailable fields explicitly marked.
- Include original and normalised values where appropriate.
- Retain source references.
- Display confidence.
- Show validation results.
- Identify unresolved conflicts.
- Generate a validation report.

Provide downloadable Excel and PDF outputs.

### MDS versioning

Implement versioned MDS records.

Example:
- MDS Draft 1.
- MDS Draft 2.
- MDS Revision 1 (Engineer Approved).

Every revision should retain:
- Field changes.
- Previous value.
- New value.
- User making the correction.
- Timestamp.
- Reason for modification.
- Approval status.

An engineer must explicitly approve the MDS.

Only an approved MDS can be used as the authoritative baseline for vendor compliance.

## MODULE 3: ENGINEER REVIEW INTERFACE

Build a professional engineering review workspace.

This is one of the most important parts of the application.

Provide a side-by-side interface:

LEFT:
- Original document viewer.
- Excel sheet or PDF preview.
- Highlighted source cell or source page where possible.
- Document navigation.

RIGHT:
- Extracted MDS fields.
- Original value.
- Normalised value.
- Unit.
- Confidence.
- Source reference.
- Validation status.
- Conflict indicators.

Engineers should be able to:

- Inspect extracted information.
- Correct values.
- Change units where justified.
- Mark a value as verified.
- Resolve conflicts.
- Mark values as not applicable with a reason.
- Add engineering comments.
- Accept or reject proposed values.
- Approve the complete MDS revision.

Do not allow the system to hide uncertain values.

Show low-confidence fields prominently.

Approval must be an explicit user action.

Maintain a complete audit history.

## MODULE 4: VENDOR OFFER COMPLIANCE

Once an MDS revision is approved, allow users to upload multiple vendor offers.

Supported formats:
- PDF.
- Excel.

Allow multiple vendors under one equipment procurement project.

### Vendor extraction

Extract relevant technical information from vendor offers using the same structured field schema wherever possible.

Preserve:
- Vendor name.
- Document name.
- Source page or cell.
- Original quoted text.
- Extracted value.
- Unit.
- Confidence.

Performance curves and drawings are only in scope for extracting key values in this prototype. Do not attempt full engineering drawing interpretation.

### Compliance engine

Compare each vendor offer against the approved MDS.

Use four classifications:

1. COMPLIANT
   - Meets the specified requirement.

2. DEVIATING
   - Does not meet the specified requirement.

3. UNCLEAR
   - The offer contains ambiguous wording or insufficient detail to determine compliance.

4. MISSING
   - The vendor has not addressed the requirement.

### Numeric comparisons

Use deterministic Python rules with configured tolerances.

Example:

MDS rated flow: 120 m3/h.

Vendor A offered flow: 115 m3/h.

Rule: Offered flow must be greater than or equal to the MDS rated flow.

Result: DEVIATING.

Explanation: Vendor flow is 4.17% below the required rated flow.

### Text clause comparisons

Use the LLM only to classify free-text requirements.

Examples:
- Mechanical seal plan.
- Casing coating.
- Inspection requirements.
- Testing requirements.

The LLM must:
- Identify the relevant vendor statement.
- Quote the vendor's original words.
- Identify the corresponding MDS requirement.
- Return Compliant, Deviating or Unclear.
- Explain the reasoning.
- Preserve the source page.

If evidence is ambiguous, return UNCLEAR.

If no relevant vendor evidence exists, return MISSING.

Never allow an LLM classification to silently override a deterministic numeric check.

### Compliance matrix

Create a comparison table:

| MDS Requirement | Vendor Offer | Check Method | Result | Evidence |
|---|---|---|---|---|

Allow users to:
- Compare multiple vendors side by side.
- Filter by compliance status.
- View source evidence.
- Inspect deviations.
- Add engineering comments.
- Override classifications with a mandatory reason.
- Record the engineer responsible for the override.

Every result must be stored with its explanation and source reference.

## MODULE 5: CLARIFICATIONS, DEVIATION REGISTER & TBE

### Clarification questions

Automatically generate draft clarification questions for:
- Deviating requirements.
- Missing requirements.
- Unclear requirements.

Questions must be grounded in actual MDS requirements and vendor evidence.

Examples:

Rated flow:
"Please confirm 120 m3/h at rated head or submit a revised performance curve."

Mechanical seal:
"Please confirm Plan 53B can be supplied, or justify Plan 53A."

Casing material:
"Please state the casing material and grade offered."

Hydrotest:
"Please state the hydrotest pressure in bar g."

Allow engineers to edit, approve and export these questions.

### Deviation register

Create a central deviation register.

Each record should contain:
- Deviation ID.
- Project.
- Equipment tag.
- Vendor.
- MDS revision.
- Requirement.
- Vendor response.
- Classification.
- Severity.
- Technical impact.
- Evidence.
- Engineer comments.
- Resolution status.
- Approval history.

### Configurable TBE scoring

Implement configurable scoring.

Initial example weights:

- Technical compliance: 50%.
- Deviation severity: 30%.
- Completeness of offer: 20%.

These are example weights and must be editable by the evaluating engineer.

Requirements:
- Validate that weights total 100%.
- Allow different configurations for each project.
- Explain how each score was calculated.
- Link every score to its underlying compliance records.
- Log manual overrides with engineer name, reason and timestamp.

Do not rank vendors using invented data.

The final TBE must present:
- Vendor comparison.
- Compliance summary.
- Major deviations.
- Missing information.
- Clarifications.
- Configurable scores.
- Technical evaluation summary.
- Engineer comments.
- Final approval status.

Generate a downloadable PDF and Excel report.

The platform is for technical evaluation, not automatic commercial selection.

# 4. DATABASE DESIGN

Use PostgreSQL with properly structured relational models.

Create appropriate entities for:

- Users.
- Projects.
- Equipment.
- Documents.
- Document extraction jobs.
- Extracted fields.
- Source references.
- Engineering rules.
- Validation results.
- MDS documents.
- MDS revisions.
- MDS field values.
- Engineer reviews.
- Approvals.
- Vendors.
- Vendor offers.
- Vendor extracted fields.
- Compliance results.
- Clarification questions.
- Deviation records.
- TBE configurations.
- TBE scores.
- Audit logs.

Use foreign keys and proper relationships.

Store uploaded documents securely outside publicly accessible frontend assets.

Implement document access controls and validate uploaded file types and sizes.

Use database transactions for important approval and revision operations.

# 5. USER INTERFACE AND EXPERIENCE

Build a polished, professional industrial engineering SaaS interface.

The design should feel like a serious enterprise procurement and engineering product.

Avoid:
- Generic AI chatbot layouts.
- Excessive gradients.
- Overly colourful dashboards.
- Unnecessary animations.
- Excessive decorative cards.
- Placeholder buttons.
- Fake charts and fake metrics.

Use:
- Clean typography.
- A restrained industrial blue, white and neutral-grey colour palette.
- Clear tables.
- Strong information hierarchy.
- Status indicators.
- Professional data visualisation.
- Responsive layouts.
- Consistent spacing.

### Main application navigation

Create these sections:

1. Dashboard.
2. Projects.
3. Equipment.
4. Document Library.
5. PDS Extraction.
6. MDS Generation.
7. Engineer Review.
8. Vendor Compliance.
9. Clarifications.
10. Deviation Register.
11. Technical Bid Evaluation.
12. Audit History.
13. Settings.

### Dashboard

Display:
- Active projects.
- Equipment under evaluation.
- Documents processed.
- Pending engineer approvals.
- Open deviations.
- Vendor compliance summaries.
- Recent activity.

Use real database values, not hardcoded statistics.

### Project workspace

Every project should have a workflow overview showing its current stage.

Show:
- Uploaded documents.
- Equipment tags.
- Extraction progress.
- MDS revision history.
- Approval state.
- Vendor offers.
- Compliance results.
- TBE status.

### Workflow visualisation

Show the five stages:

PDS Extraction → MDS Generation → Engineer Review → Vendor Compliance → TBE & Bid Outputs.

Clearly distinguish completed, active, pending and blocked stages.

# 6. WORKED DEMONSTRATION SCENARIO

The prototype must include a complete demonstration using synthetic data for one centrifugal pump.

Equipment tag: P-101.

Use the following example values from the project presentation.

### Approved MDS requirements (demonstration data)

1. Rated flow: 120 m3/h.
2. Mechanical seal: API 682 Plan 53B.
3. Casing material and grade: A defined requirement must be supplied in the demonstration MDS.
4. Hydrotest: 1.5 × MAWP.
5. Motor: 30 kW, IP55.

For any requirement without a supplied numerical value, clearly mark the demonstration assumption and make it editable.

### Vendor A offer

1. Rated flow: 115 m3/h at rated head.
2. Mechanical seal: "Plan 53A offered."
3. Casing material: Not stated.
4. Hydrotest: "As per standard practice."
5. Motor: 30 kW, IP55.

### Expected classifications

| Requirement | Expected result |
|---|---|
| Rated flow | Deviating |
| Mechanical seal | Deviating |
| Casing material | Missing |
| Hydrotest | Unclear |
| Motor | Compliant |

### Expected clarification questions

Rated flow:
"Please confirm 120 m3/h at rated head or submit a revised performance curve."

Mechanical seal:
"Please confirm Plan 53B can be supplied, or justify Plan 53A."

Casing:
"Please state the casing material and grade offered."

Hydrotest:
"Please state the hydrotest pressure in bar g."

Motor:
"No clarification needed."

Build this scenario so that a user can actually upload or open the synthetic files, process them and follow the entire workflow.

The expected results must be produced by the actual implemented extraction and compliance logic, not by hardcoding the final classifications into the frontend.

# 7. VALIDATION AND TESTING

Create a testing framework using synthetic or sanitised documents.

Include:
- Excel PDS files.
- Text-based PDF PDS files.
- Scanned PDF test files.
- Approved gold-standard MDS data.
- Multiple vendor offers.
- Seeded missing values.
- Unit conversion errors.
- Conflicting values.
- Ambiguous text clauses.

Test the system against manually prepared gold-standard data.

Implement tests for:

1. MDS field extraction accuracy.
2. Unit conversion correctness.
3. Missing and conflict detection.
4. Numeric compliance.
5. Text clause classification.
6. Source traceability.
7. MDS versioning.
8. Engineer approval.
9. Deviation and clarification generation.
10. TBE scoring.
11. Audit logging.

### Proposed proof-of-concept targets

These are targets, NOT achieved results.

| Metric | Target |
|---|---|
| MDS field accuracy | ≥95% |
| Unit error rate | <1% |
| Missing/conflict detection recall | ≥90% |
| Compliance classification accuracy | ≥85% |
| Traceability coverage | 100% |
| Engineer preparation time saved | ≥50% |

Report results separately for Excel, text PDF and scanned PDF.

Do not claim that the prototype achieves these targets until measured.

# 8. SECURITY, PRIVACY AND ENGINEERING ACCOUNTABILITY

Implement these principles throughout the application.

- Use a self-hosted LLM.
- Do not send documents to external LLM APIs.
- Use synthetic or sanitised test documents.
- Do not expose uploaded documents through public URLs.
- Validate all document uploads.
- Maintain audit history.
- Require explicit approval for MDS revisions.
- Log all engineering overrides.
- Do not let the AI approve engineering requirements.
- Do not automatically release MDS documents to vendors.
- Never fabricate engineering data.
- Never silently resolve conflicting values.
- Mark uncertain results as Unclear.
- Use mentor-approved summaries of licensed engineering codes only.

API 610, API 682 and ASME B73.1 are relevant standards in the project context.

Do not reproduce copyrighted standards or invent their detailed requirements. Implement only approved, configurable rule summaries supplied by the mentor.

# 9. IMPLEMENTATION STRATEGY

Build the prototype incrementally, but design the architecture for the complete workflow.

Do not attempt to generate the entire application as a single unstructured implementation.

Follow these milestones:

### Phase 1 — Foundation and data schema

- Inspect the existing repository.
- Establish backend and frontend architecture.
- Set up PostgreSQL.
- Create database migrations.
- Create project and equipment management.
- Build the application shell and navigation.
- Implement document upload and storage.

### Phase 2 — Parsing and extraction

- Implement Excel parsing.
- Implement PDF parsing.
- Add scanned PDF OCR support.
- Define the pump field schema.
- Implement structured extraction.
- Add provenance and confidence.
- Add missing and conflict detection.

### Phase 3 — Rules and draft MDS

- Implement Pint conversions.
- Build the deterministic rules engine.
- Implement validation reports.
- Generate draft MDS documents.
- Add Excel and PDF exports.

### Phase 4 — Engineer review

- Build the side-by-side review interface.
- Add field correction.
- Add source evidence navigation.
- Implement MDS versioning.
- Implement approvals.
- Implement audit logging.

### Phase 5 — Vendor compliance

- Implement vendor document upload.
- Parse vendor offers.
- Implement numeric checks.
- Implement text clause classification.
- Generate compliance matrices.
- Add clarification generation.
- Add deviation registers.

### Phase 6 — TBE and evaluation

- Implement configurable scoring.
- Generate technical comparison reports.
- Add evaluation explanations.
- Add report exports.
- Test the complete workflow.
- Prepare a reproducible demonstration.

The proposed project schedule is 12 weeks:

- Weeks 1–2: Data and schema.
- Weeks 3–4: Parsing and extraction.
- Weeks 5–6: Rules and draft MDS.
- Weeks 7–8: Engineer review.
- Weeks 9–10: Vendor compliance.
- Weeks 11–12: TBE and evaluation.

# 10. IMPORTANT DEVELOPMENT INSTRUCTIONS

Before writing code:

1. Inspect the entire existing repository.
2. Identify existing frameworks, dependencies and conventions.
3. Identify what is already implemented.
4. Do not overwrite working code unnecessarily.
5. Create a clear implementation plan.
6. Identify dependencies and potential technical limitations.
7. Establish the initial database schema and architecture.

Then begin implementation.

Do not stop after producing a plan.

Start building the first working vertical slice.

### Development expectations

- Build actual backend APIs.
- Build actual frontend screens.
- Connect the frontend to the backend.
- Connect the database.
- Implement real document processing.
- Implement real validation logic.
- Add meaningful error handling.
- Add loading and processing states.
- Add automated tests.
- Include synthetic demonstration files.
- Provide setup instructions.
- Provide environment variable examples.
- Make the application runnable locally using documented commands.

Do not:
- Build a frontend with fake functionality.
- Hardcode dashboard statistics.
- Fake document extraction.
- Hardcode compliance results.
- Use random confidence scores.
- Use arbitrary engineering thresholds.
- Invent missing engineering values.
- Use external LLM APIs.
- Leave major buttons non-functional.
- Build all modules as one giant component.

If a feature depends on an unavailable model, document or mentor-approved rule, create a clear integration boundary and a working demo alternative. Label demo behaviour honestly.

### Definition of a successful initial prototype

A user must be able to:

1. Create a centrifugal pump project.
2. Upload a PDS in Excel or PDF.
3. Extract structured engineering information.
4. View the source of every extracted field.
5. See missing, conflicting and uncertain values.
6. Normalise engineering units.
7. Generate a draft MDS.
8. Review and correct the draft.
9. Approve and version the MDS.
10. Upload a vendor offer.
11. Compare it against the approved MDS.
12. See Compliant, Deviating, Unclear and Missing classifications.
13. Inspect the evidence behind each classification.
14. Generate clarification questions.
15. Review the deviation register.
16. Configure and calculate TBE scores.
17. Export the final technical evaluation.

The prototype should demonstrate this complete workflow using synthetic centrifugal pump data.

---

# FINAL INSTRUCTION

Treat the uploaded project presentation as the functional and technical specification for this product.

Preserve its scope, engineering principles, proposed architecture, assumptions, limitations and validation objectives.

The most important feature is not the use of AI. It is the combination of deterministic engineering validation, AI-assisted document interpretation, complete source traceability and engineer-controlled approval.

Build DataSheet Pilot as a real, extensible engineering software product.

Begin by inspecting the repository and establishing the foundation. Then implement Phase 1 and continue into the first working PDS-to-MDS vertical slice.

At the end of each milestone:
- Summarise what was implemented.
- List the files created or modified.
- Report tests and their results.
- Identify incomplete features.
- Explain how to run and verify the implementation.
- State the next milestone.

Do not claim a feature is complete unless it has been implemented and tested.
