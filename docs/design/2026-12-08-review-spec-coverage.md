# Adversarial review: spec coverage of the three design passes (2026-12-08)

Archived reviewer output. Resolutions are recorded in `docs/project-management/decision-log.md`.

## Overall

Taken together, the three passes cover the brief well. Data model maps all 22 brief entities and every attribute the brief lists for extracted fields, rules and deviations. Delivery maps all 11 test categories and all 13 navigation sections, and drafts a complete AGENTS.md. All three reproduce the five P-101 classifications, and Engines asserts the exact clarification strings. I checked the arithmetic with Decimal: 528 USgpm = 119.92184531712 m³/h; the shortfall is 4.1667%; Engines' TBE scores of 46.80/88.20/74.40 and Data model's 57.333 fixture are internally correct. The one error is Data model's 30 kW to hp golden value. Two blockers concern this turn's user request: Delivery's first task runs git init, and no pass properly specifies the git-ignored docs/private/ area. Five major gaps remain: the nine TBE report sections are never listed; number formatting could break the exact deck wording ('120 m³/h'); the no-LLM demo adapter is undefined and could become fake extraction; demo-assumption values could be filled into real projects automatically; and deterministic matching of designations in hedged text can produce false COMPLIANT results. About 25 contradictions, many of them names, IDs and paths, need one naming table and one DA/OQ register before any doc is written. Otherwise the docs set will contradict itself.

## Issues

### 1. [blocker] Delivery pass §7 task S-01; Phase 1 definition of done ('git tag schema-v1.0'); §3 Windows pitfalls ('git config core.autocrlf false')

**Issue.** The first planned task runs 'git init -b main' in the same task as the docs work and the PDF move. Later steps need git config and a git tag. This turn's user request is documentation only, with no git init yet. Nothing in any pass marks which tasks belong to the current step. If the merge reuses S-01 as 'this step', the plan breaks the request.

**Fix.** Add an explicit S-00 'current step, docs only' task. It writes AGENTS.md (plus an optional one-line CLAUDE.md), the docs tree, and plain-text .gitignore and .gitattributes files so they take effect when git is initialised later. It also moves the deck. It must not run git init, git config or git tag, and must not create pyproject, compose, migrations, config YAML or any code. Make 'git init' its own later step that waits for the user's go-ahead. Make the Phase 1 'git tag schema-v1.0' done-criterion conditional on that step.

### 2. [blocker] Delivery pass §8 docs tree and S-01 .gitignore list; Engines pass §13 (docs/private/...); Data model pass §13 (docs/internal/...); Delivery §9 AGENTS.md draft

**Issue.** No pass specifies the requested git-ignored docs/private/ area. Delivery has no private area, and its .gitignore list (storage/, .venv/, node_modules/, reports/evaluation/_scratch/, .env) leaves it out. Engines writes to docs/private/ but never ignores it. Data model uses docs/internal/. No pass says what is private and what is shared team documentation. The AGENTS.md draft has no rule about private material.

**Fix.** Add docs/private/ to the tree with a tracked README that explains its purpose. In .gitignore use 'docs/private/*' and '!docs/private/README.md', written now, before any git init. Keep the in-depth team docs committed under docs/ so all four members and their agents get them. Use docs/private/ only for local-only material: the deck and the verbatim brief (see contradiction 1), mentor-restricted rule summaries, personal notes. Add AGENTS.md rules: never copy private content into committed files or code; never make a private file a required input; treat a missing docs/private/ as normal.

### 3. [major] All passes: Data model §2.3 J (tbe_evaluations.summary, exports tbe_pdf/xlsx); Engines §10; Delivery §1 exports/tbe_pdf.py, §8 exports.md, §7 Phase 6 deliverables

**Issue.** No pass lists the nine sections the brief requires in the final TBE: vendor comparison, compliance summary, major deviations, missing information, clarifications, configurable scores, technical evaluation summary, engineer comments, final approval status. None requires the 'technical evaluation only, not commercial selection' statement either. Success step 17 therefore has no acceptance definition. Only Data model models TBE approval; Delivery's Phase 6 plan has no TBE approval task.

**Fix.** Write a TBE report spec in clarifications-deviations-tbe.md and exports.md. For each section give its data source: tbe_scores plus score inputs; major and critical deviations; MISSING results; approved clarifications; comments on the evaluation; approvals. Apply a DRAFT watermark until the TBE is approved. Add TBE submit and approve, as Data model specifies, to Delivery's Phase 6. Add an export test that checks every section heading in both the PDF and the Excel output, and map it to step 17 in success-criteria.md.

### 4. [major] Data model §3.4(b) (draft value from a demo_assumption source), §8.3 config/demo/assumptions.yaml, §3.7; Engines §8.1 (casing 'entered as demo_assumption'); Delivery §5 gold 'casing DA-001' and §6 metric 5

**Issue.** No pass says how a demo-assumption value gets into an MDS. Data model reads as if the generator inserts DA-003 (ASTM A216 WCB) into the draft automatically from config. Done generically, that fills invented engineering values into any project (do-not list). Also, a DA-sourced field has no source cell or page. Delivery's traceability metric (every populated field must resolve through locators.resolve()) and Engines' anchor resolver would then fail the casing row, so the 100% target cannot be reached. Only Data model splits these fields into a separate category.

**Fix.** Preferred: write each P-101 DA requirement into a synthetic source document. For example, add a MaterialSpec_P-101.pdf page headed 'DEMONSTRATION ASSUMPTION DA-nnn - SYNTHETIC'. The value is then extracted with a real page link and stays editable. Otherwise, allow DA values only through an explicit, audited engineer action, and only on projects flagged synthetic. Forbid the generator from filling DA values. State in metrics-definitions.md how manual and DA entries count in the traceability denominator.

### 5. [major] Engines §7.1 R3 code_match/material_match and §7.2 precedence ('a deterministic result is final'); Data model §5 step 3; Delivery §5 Vendor C ('Plan 53B or equivalent') and Vendor D ('seal plan to suit')

**Issue.** For seal plans and materials, a deterministic code comparison on a value pulled from free text is final; if the LLM disagrees, the row is only flagged. Exclusion phrases are checked only when there is no candidate value (R1). So 'Plan 53B or equivalent', 'Plan 53B not included' and 'ASTM A216 WCB or equal' all come out COMPLIANT. That breaks the core rule 'ambiguous -> UNCLEAR' and would misclassify Delivery's own Vendor C fixture. It also departs, without a logged decision, from the brief and deck, where the seal plan is an LLM-classified text clause.

**Fix.** Run a hedge, negation and alternative lexicon on the verified quote of every designation taken from text: 'or equivalent/equal/similar', 'not included/offered', 'alternative', 'to suit', 'subject to', 'optional'. These give UNCLEAR(qualified_designation) or DEVIATING(explicit_exclusion). Keep deterministic precedence absolute only for numeric checks. For codes and materials taken from text, the final result is the more conservative of the deterministic and LLM results; it is never COMPLIANT if either says unclear or deviating. Add a fixture for each phrase. Record the seal-plan method change in decision-log.md.

### 6. [major] Engines §3.1 (rated_flow display_decimals: 2), §9 format_quantity; Data model §8.2/§8.3 (display_precision: 1, {required_display}); Delivery §5 gold ('expected clarification intent'), §6 e2e (asserts 2/1/1/1 class counts)

**Issue.** No pass defines what precision is used to print requirement values. Using the configured display precision turns the rated-flow question into 'Please confirm 120.00 m³/h…' (Engines) or '120.0 m³/h…' (Data model) instead of the deck's '120 m³/h'. Delivery's gold stores only the 'intent' of each question, and its e2e checks only class counts. A wrong row-to-class mapping or wrong wording would still pass.

**Fix.** State that requirement values in clarifications, explanations and the matrix use the approved MDS value's own precision (rated flow: 0 dp from the template), with unit strings 'm³/h' and 'bar g'. Store the five exact deck strings in gold/compliance/vendor_A. Make the e2e and Playwright tests check each row: flow -> Deviating, seal -> Deviating, casing -> Missing, hydrotest -> Unclear, motor -> Compliant. They should also check the exact clarification text and 'Vendor flow is 4.17% below the required rated flow'.

### 7. [major] Delivery §0 D7, §2 DSP_LLM_PROVIDER=demo, §6 (CI e2e and Playwright run on the demo provider), §9 P11; Engines §3.6 fallback and §12 ReplayProvider; Data model adapter_kind 'demo_rules', method 'demo_adapter' (prior 0.50)

**Issue.** Delivery never says what its 'demo' LLM provider does, yet CI e2e and Playwright run on it. If it replays recorded or file-specific outputs, it is fake extraction with hard-coded compliance results (both on the do-not list), and the worked-example tests prove nothing. The three passes also disagree on its name, UI label ('Demo extractor - not AI' / 'Rule-based fallback (no AI)' / 'DEMO keyword adapter - not AI') and confidence prior (0.50 vs 0.80).

**Fix.** Define one no-LLM adapter: deterministic regex and lexicon extraction and clause reading that works on any document, with no per-file fixtures, no recorded replies and no P-101 special cases. Allow ReplayProvider only under tests/ and enforce that with import-linter. Use one enum value, one UI and export label, and one confidence prior. In no-LLM mode the matrix 'Check method' must read 'Pattern check (no AI)', never 'LLM text check'.

### 8. [minor] Data model §5 Clarifications (model_invocations.purpose 'clarification_draft'); Engines §9 'Optional LLM rephrasing'

**Issue.** Using the LLM to rephrase clarification questions is free-text generation. The core principles limit the LLM to structured extraction and reading free-text clauses. Being off by default does not keep it out of the product.

**Fix.** Remove LLM rephrasing from scope and keep clarifications template-only. Drop 'clarification_draft' from the invocation purposes.

### 9. [minor] Delivery §1 backend/app/exports/ (mds_xlsx, mds_pdf, validation_report_pdf, tbe_xlsx, tbe_pdf only) vs Phase 5 'clarification drafts (edit, approve, export)'

**Issue.** There is no exporter for clarifications (the brief says 'engineers edit, approve, export') or for the vendor compliance matrix (a deck output). Data model's exports.kind lists both, so the two passes disagree.

**Fix.** Add clarifications_xlsx and compliance_matrix_xlsx exporters with tests (deviation_register_xlsx optional), and align the module list with exports.kind.

### 10. [minor] Delivery §7 cut list

**Issue.** 'Must stay' covers only Excel and text-PDF PDS, so scanned-PDF PDS can be cut by omission. Scanned PDF is a format the brief requires, and the deck and brief report results separately for it. The cut list also drops '.xls' and 'uploaded-template fill', both brief requirements, without mentor sign-off.

**Fix.** Add scanned-PDF PDS (OCR) to must-stay. Mark each cut that drops a brief requirement as needing mentor agreement and a decision-log entry, and show it in status.md.

### 11. [minor] Delivery §8 (domain/field-schema.md and rules-catalogue.md marked GENERATED) and AGENTS.md §10 ('never edit generated docs by hand')

**Issue.** In this documentation-only step there is no YAML and no generator. Those pages cannot be generated, and AGENTS.md forbids writing them by hand, so the docs set would ship empty pages or break its own rule.

**Fix.** Write them now as hand-authored design specs headed 'Design draft - replaced by generated file at M1 (S-08)'. Switch them to generated pages once the YAML exists.

### 12. [minor] Delivery §7 S-01 and §8 docs/archive/build-brief-2026-12-08.md ('verbatim')

**Issue.** The plan archives 'the original build brief, verbatim', but the passes worked from the lead's condensed brief ('the team spec, condensed'). Filing that as verbatim would misstate where the spec came from.

**Fix.** Archive the user's original spec text exactly as given, or name the file 'condensed brief' and point to the original.

### 13. [minor] Delivery §9 AGENTS.md draft

**Issue.** Gaps: (a) no 'current state' section (docs only, no git, uv and Postgres not set up), so agents would run poe and uv commands that don't exist yet or try to install tools; (b) no docs/private rules; (c) no 'technical evaluation only, never commercial ranking' rule and no 'never rank on invented or unconfirmed data' rule; (d) rules from the other passes are missing: ReplayProvider and recorded replies are test-only, any engine change needs reference tests plus a version bump (Engines §13), and the full append-only table list (Data model §13); (e) no rule to keep AGENTS.md itself current. It also fixes choices the other passes contradict: the 'approver' role, processing_jobs, R-<AREA>-nnn IDs, docs/archive paths.

**Fix.** Add these sections and rules. Take every path, role and ID in it from the merged naming table and the DA/OQ register.

### 14. [minor] Data model §8.1 golden tests

**Issue.** '30 kW -> 40.2306621 hp(mech)' is wrong. 30000 W / 745.69987158227 W = 40.2306627 (checked with Decimal). Engines' 40.2307 is right. A wrong golden value either fails a correct implementation or gets 'fixed' into the code.

**Fix.** Change it to 40.2306627. Keep one golden conversion table checked independently of product Pint code. The other values are correct: 528 USgpm = 119.92184531712 m³/h; 10 bar g = 145.0377377302 psig; 150 mm = 5.90551181102 in.

### 15. [minor] Delivery §5 variants (PDS_P-101_unitswap.xlsx: 528 labelled m3/h, °F value in a °C column) and OQ-016 (no plausibility ranges); Engines §12 (head in ft labelled m, caught by VAL-CONS-001)

**Issue.** Delivery's seeded unit swaps can only be caught if a second document conflicts, and no conflicting document is specified. No pass says whether a seeded swap counts toward detection recall (target ≥90%) or the unit error rate (target <1%). Both metrics are therefore undefined for these cases.

**Fix.** In manifest.yaml, record for each seeded error the mechanism expected to catch it (cross-document conflict, VAL-CONS-001, VAL-TEMP-001) and which metric it counts toward. Pair each swap variant with a conflicting spec, or use Engines' physics-checkable swap.

### 16. [minor] All passes (document types exist; Engines VAL-MAT-001 list_ref; Data model ProjectSettings.approved_materials; Delivery MaterialSpec/ClientRequirements PDFs)

**Issue.** No pass explains how project specifications, client requirements and material specifications feed the MDS, or how the approved-materials list gets filled. The deck says offers are 'checked against MDS, enquiry, material specs and code rules'.

**Fix.** Document three things. All requirement documents are extraction sources for the same schema and can raise cross-document conflicts. The approved-materials list is entered by the engineer with a source reference to the material-spec page. Vendor compliance runs only against the approved MDS, which carries the spec requirements; log this as the team's reading of the deck wording.

### 17. [minor] Data model §2.6 v_equipment_workflow; Delivery §1 /p/:projectId and S-26

**Issue.** No pass lists the nine things the brief says the project workspace must show: stage, documents, tags, extraction progress, MDS revision history, approval state, vendor offers, compliance results, TBE status. Data model's view also marks a stage 'Blocked' when the previous stage is merely unfinished (Engineer Review: 'No revision'; Vendor Compliance: 'No approved revision'), so a new project shows red blocked stages. The stage is per tag, with no rule for the project-level stage.

**Fix.** List the workspace panels in frontend.md. Define Blocked as 'a defect stops progress' (failed job, approval-gate blockers, stale run) and Pending as 'previous stage not finished'. Define the project stage as the least-advanced tag, or show stages per tag.

### 18. [minor] Delivery §4 R15 (performance curves by manual entry only), §0 D10, R1 and cut list; Engines D7 (Docling optional)

**Issue.** The deck and brief say performance curves are read for key values and Docling is the PDF layout and table parser. Both are demoted without a mentor question or decision-log entry, unlike Outlines (OQ-014).

**Fix.** Add mentor questions and decision-log entries for 'curves: engineer-entered key values with a page reference' and 'Docling optional, kept only if the evaluation harness shows a gain'.

### 19. [minor] Data model §9 ('no physical purge'), §2.4 append-only document_artifacts

**Issue.** If a confidential or non-synthetic file is uploaded by mistake, the design keeps its blob and derived artefacts forever. data_classification is only what the user declares, and the brief's security model relies on synthetic or sanitised data only.

**Fix.** Add an admin-only, audited purge CLI, run as the schema owner. It removes the blob and its artefacts, writes a tombstone with the reason, and marks dependent references 'source purged'. It is the only physical-delete path.

## Contradictions between passes

### C1. Docs location and where the proposal PDF goes

**Positions.** Data model: docs/internal/..., deck at docs/internal/proposal/. Engines: docs/private/engines/..., deck at docs/private/proposal/. Delivery: committed docs/{product,domain,architecture,adr,development,evaluation,project-management,archive}, deck at docs/archive/proposal/, verbatim brief at docs/archive/, no private area.

**Recommendation.** Use Delivery's committed tree as the base and fold in the Data model pages (data model, provenance, storage) and the Engines pages (engines/01-08). Add a git-ignored docs/private/. Move the deck to docs/private/proposal/09368.pptx.pdf and put the original brief beside it. This is the safer default: an ignored file can be un-ignored later, but a pushed one cannot be recalled. AGENTS.md should cite the committed docs/product/requirements.md as the shared spec and the PDF as a local-only source. Confirm with the user at plan approval whether the deck should be shared instead.

### C2. Job queue table and scope

**Positions.** Data model: extraction_jobs for PDS and vendor extraction only; compliance runs, MDS generation and exports are not queued. Engines: document_extraction_jobs 'and similar'. Delivery: generic processing_jobs with job_type document_extraction, vendor_offer_extraction, validation, mds_generation, compliance_run, export, plus heartbeat and reaper; AGENTS.md requires all long work to run as jobs.

**Recommendation.** Use Delivery's processing_jobs for all long work; compliance runs call the LLM. Add a 1:1 document_extraction_jobs detail table, named after the brief entity, holding Data model's pipeline, adapter_kind, model_digest and parser_versions.

### C3. Vendor extracted values table

**Positions.** Engines §11: a single extracted_fields table with role ∈ {requirement_source, vendor_offer}, while its own §7.1 reads from vendor_extracted_fields. Data model D7 and Delivery: a separate vendor_extracted_fields table.

**Recommendation.** Use separate tables that share a mixin (Data model D7). This matches the brief entity list and guarantees a vendor value can never enter an MDS.

### C4. Unit for compliance results, deviation records and scoring

**Positions.** Data model: one compliance_result per field_key; display rows are rolled up; scores and deviations use the per-field results. Engines: compliance_items roll several checks into one row (motor = power + IP), and that row is the unit for both scoring and deviation records.

**Recommendation.** Make the matrix row the unit for result, score and deviation, as in Engines. This matches the deck's five rows and 'every score links back to these rows'. Keep the per-field checks as stored, linked evidence, and list the failing checks in each deviation record.

### C5. TBE formulas, severity scale and severity source

**Positions.** Data model: S_tc = C/N; S_c = (N−M)/N, so Unclear counts as complete; severity points minor/major/critical = 1/3/5; a score is incomplete until an engineer sets every severity; fixture {D,D,M,U,C,C} = 57.333. Engines: per-row TC; DS with severity weights 1.0/0.6/0.3 defaulted from config; CO gives Unclear 0.5 credit; Vendors A/B/C = 46.80/88.20/74.40 (verified). Delivery: severity scale major/minor/info, engineer-assigned, default unassigned. On the deck's five Vendor A rows, Data model's formulas give 48.800 and Engines' give 46.800, so the worked-example score depends on this choice.

**Recommendation.** Use Engines' formulas and fixtures, plus Data model's rule that severity is proposed from config but must be confirmed by an engineer before a score is complete or rankable. Use one scale: minor/major/critical. Label every parameter as a demo assumption and send them to the mentor as one question. Add a 'confirm severities' step to the e2e flow.

### C6. How the MDS rated flow becomes 120 m³/h (from 119.92)

**Positions.** Data model: an MDS rounding setting (DA-001) produces 120 automatically and keeps the unrounded value. Engines: rule DR-FLOW-01 proposes 120 (0 dp, half-up) and needs engineer acceptance. Delivery: the engineer corrects it to 120 by hand with a reason.

**Recommendation.** Use Engines' proposed rule with explicit engineer acceptance, so provenance stays a rule derivation linked to Sheet1!C14 rather than a hand-typed value. Store Data model's unrounded value and rounding record. Ask the mentor about the rounding mode: ceiling is the conservative choice for a minimum requirement and also gives 120.

### C7. Bare 'HP' conversion

**Positions.** Data model: bare 'HP' is ambiguous and is not converted unless the project's unit policy (hp_means) is set. Engines: 'hp' and 'bhp' are converted as mechanical horsepower by default. Delivery: not addressed.

**Recommendation.** Use Data model's policy gate, which follows the brief's 'do not convert when ambiguous'. The P-101 demo project sets hp_means=mechanical as a labelled demo assumption, so kW↔HP is still demonstrated.

### C8. Absolute pressure on a gauge-typed field

**Positions.** Data model: an absolute value on a gauge field is basis_mismatch, an error with no value. Engines: suction pressure accepts gauge or absolute and stores the basis; converting between bases needs a configured atmospheric reference.

**Recommendation.** Use Engines: store the value with its stated basis, convert only within the same basis, and flag only when a comparison needs a basis change and no atmospheric reference is configured. Never assume atmospheric pressure.

### C9. MDS approval gate

**Positions.** Data model: any unresolved conflict or 'unclear' field blocks approval; every flagged field (low confidence, OCR, demo assumption) must be reviewed; a fresh validation run with acknowledgements; password re-entry; content hash. Engines: blocks only unresolved conflicts on populated required fields, unaddressed rule failures and unanswered proposed values, with no low-confidence review. Delivery: unresolved conflicts plus missing required fields.

**Recommendation.** Use Data model's gate. It is the only one that enforces the deck's 'low-confidence fields must be reviewed', and it stops an approved MDS from containing an unresolved conflict on an optional field.

### C10. Confidence model and review threshold

**Positions.** Data model: 4 multiplied factors, threshold 0.85, fuzzy label match ≥0.85, demo-adapter prior 0.50, stored as numeric(4,3). Engines: 7 factors plus an agreement bonus, rounded to 2 dp, capped at 0.99, threshold 0.80, rapidfuzz ≥92, stored as NUMERIC(3,2). Delivery: threshold 0.80, heuristic in confidence.yaml.

**Recommendation.** Use Engines' factor model with parameters in confidence.yaml (Delivery). One threshold of 0.80, labelled as a demo assumption. Store the factors as JSON, use numeric(4,3), and produce the calibration table at M4.

### C11. Stored precision and golden values

**Positions.** Data model: unconstrained NUMERIC, normalised values kept to 12 significant digits (528 USgpm -> 119.921845317). Engines: NUMERIC(38,10) at 10 dp (-> 119.9218453171). Delivery: precision.yaml.

**Recommendation.** Use unconstrained NUMERIC so Postgres never rounds silently, with one documented precision rule in precision.yaml (12 significant digits). Regenerate every golden value from a single table.

### C12. Extracted-field column names and status values

**Positions.** Data model renames the brief's attributes (original_text, document_id; source_location only via a join) and uses status pending_review|accepted|rejected|superseded, with engineer review on MDS field values. Engines uses the brief's names exactly (original_value, source_document_id, source_location, conflict_flag) and status pending_review|verified|corrected|rejected|not_applicable|superseded on the extracted field itself.

**Recommendation.** Use the brief's attribute names in the database and API so coverage can be checked, keeping a numeric original as an extra column. Keep Data model's split: extracted values are unchangeable evidence, and verify, correct and not-applicable actions live on MDS field values with a review history.

### C13. Roles and approver model

**Positions.** Data model: global admin/user plus per-project viewer/engineer/lead_engineer; the approver must differ from the submitter by default; password re-entry on approval. Delivery: global viewer/engineer/approver/admin, a single approver (OQ-018/DA-008), seeded engineer@demo and approver@demo accounts.

**Recommendation.** Use per-project roles, since the brief requires document access control, and name the approving role 'approver'. Keep the independent-approver rule configurable, on by default. The e2e and Playwright tests use two accounts, with password re-entry on approval.

### C14. Which LLM hosts are allowed

**Positions.** Engines: loopback, all private-network (RFC1918) addresses, host.docker.internal, and remote hosts listed in DSP_LLM_ALLOWED_HOSTS (the rented GPU). Delivery: only localhost, 127.0.0.1, host.docker.internal and ollama; the rented GPU is reached only through an SSH tunnel to localhost.

**Recommendation.** Use Delivery: tunnel only, no private-network wildcard, never expose port 11434. Ollama has no authentication or TLS, so listing the remote host directly would send project data in plain text to an open endpoint.

### C15. PostgreSQL version

**Positions.** Data model: PostgreSQL 18 (uses the built-in uuidv7() default and the PG18 volume path). Delivery: postgres:17-alpine in compose and CI, with the native PG17 installer as fallback.

**Recommendation.** Use PG18 everywhere: compose, CI and the fallback installer. Alternatively stay on 17 and drop the uuidv7() database default, generating UUIDv7 in the app. Do not mix versions.

### C16. Rule approval granularity, IDs and severities

**Positions.** Engines: approval status per rule file (demo or mentor_approved); IDs VAL-, DR-, CMP-. Data model: one row per rule with its own approval status (system_check, proposed, demo_assumption, mentor_approved, retired); IDs VAL-, SYS-, DRV-; severities error, warning, info. Delivery: IDs R-<AREA>-nnn; severities info, warning, error, blocking.

**Recommendation.** One row and one approval status per rule, since the brief gives each rule its own source or approved reference, plus a ruleset hash recorded per run. Use Data model's ID prefixes plus CMP- for compliance checks. Severities error, warning, info, where error blocks approval.

### C17. Demo-assumption and mentor-question registers

**Positions.** Data model: DA-001…015 and Q1…Q16. Engines: MQ-01…21. Delivery: DA-001…008 and OQ-001…018. The same IDs mean different things: DA-001 is rated-flow rounding in Data model but casing material in Delivery; DA-003 is casing in Data model but hydrotest MAWP in Delivery.

**Recommendation.** Keep one demo-assumptions register (DA-nnn) and one mentor-question log (OQ-nnn). Merge and renumber them once, before any doc cites them, and link each OQ to its DA. Retire the MQ- and Q- prefixes.

### C18. Synthetic test data

**Positions.** Engines: Vendor B deviates on motor IP54; Vendor C is scanned with 530 USgpm, CF8M casing and a 30 bar g hydrotest; no Vendor D; the .xls file is saved once from Excel; generator in scripts/; scans at 200 dpi with 0.4° rotation. Delivery: Vendor B addresses every item; Vendor C has USgpm, 'Plan 53B or equivalent' and IP54; Vendor D is ambiguous; .xls generated with xlwt; generator in devtools/demo_data; 300 dpi, 0.6° rotation, three noise levels; a held-out split.

**Recommendation.** Use Delivery's single scenario file, generator location, determinism checks and held-out split. Take the Vendor B and C content from Engines, because their verified scores are already fixtures. Add Delivery's Vendor D for ambiguity, and keep 'or equivalent' wording only in D, expecting UNCLEAR. Generate the .xls with xlwt so it is reproducible.

### C19. Filling the approved MDS template

**Positions.** Data model: a cell mapping (field_key -> sheet, value cell, unit cell) applied to an unchanged approved template. Delivery: the approved template contains {{field_key}} placeholder cells.

**Recommendation.** Use the cell mapping. Placeholders mean editing the client's approved template, so it would no longer be the approved document. The mapping can be proposed by label matching and confirmed by the engineer.

### C20. Releasing the MDS to vendors

**Positions.** Data model: an explicit, audited 'release to vendors' action, but vendor offers only require the MDS to be approved. Engines and Delivery: no release step; draft exports carry a DRAFT watermark.

**Recommendation.** Keep approval as the only gate for vendor compliance, as the brief says. Keep an explicit, audited release action as the only way to produce an un-watermarked MDS export for vendors. Drafts are always watermarked 'DRAFT - NOT FOR VENDOR RELEASE'.

### C21. Engineer confirmation of compliance results

**Positions.** Engines: results decided with LLM help are labelled 'engineer confirmation required', and ranking needs every row reviewed by an engineer. Data model: compliance results can be overridden but have no confirmation state.

**Recommendation.** Add a review state and an audited 'confirm' action to compliance results. A TBE is only complete once every LLM-decided or review-flagged result has been confirmed.

### C22. When the LLM runs during PDS extraction, and which schema features it gets

**Positions.** Engines: one LLM call per field group whenever a model is available; the group schemas use regex patterns and type arrays. Delivery: the LLM runs only on fields the label matcher left unresolved and on free text; schemas avoid 'pattern' and 'oneOf'.

**Recommendation.** Default to Delivery's leftovers-only mode, with an evaluation switch to run all groups. Use Delivery's Ollama-safe schema subset, and check anchor IDs in Pydantic and in quote verification rather than in the grammar.

### C23. PDF source-reference format and highlight boxes

**Positions.** Engines: text references like 'Page 2, Line 14' and 'Page 1, OCR row 14 (scanned)'; boxes in PDF points plus page size. Data model: text references include the section heading ('Page 4, "6.3 Testing"') and OCR confidence; points plus page size. Delivery R5: boxes normalised to 0..1.

**Recommendation.** Store boxes in points with the page size, and derive normalised boxes for the viewer. Use one reference format in locators.py that includes the section heading when known, because the brief requires table and section information for PDFs.

### C24. Audit hash chain

**Positions.** Data model D9: the hash-chained audit log is core, added by a Phase 1 migration. Delivery cut list: 'audit hash chain' can be cut.

**Recommendation.** Append-only triggers and database grants without UPDATE or DELETE must stay. The hash chain goes last on the cut list.

### C25. Naming and paths

**Positions.** Config root: config/ (Data model) vs backend/config/ (Engines, Delivery). Schema versioning: a new hash-locked file per version (Data model) vs editing v1.yaml with a version bump (Delivery) vs 'version: 1' (Engines). Storage: DSP_DATA_DIR content-addressed (Data model) vs DSP_STORAGE_DIR with per-document v{n} folders (Delivery) vs storage/{project}/{document} (Engines). Replacing a document: a new row (Data model) vs a new version folder (Delivery). Table names: model_invocations / llm_calls / llm_invocations; field_conflicts / field_resolutions; document_artifacts / document_parses; exports / generated_exports. Group keys: bearings_lubrication vs bearings_and_lubrication. Field keys: differential_head_rated vs differential_head; viscosity split vs single. extraction_method values differ. Upload limits: 50 MB/300 pages vs 25 MB/60 pages. Override reason: at least 10 vs 15 characters. Migration numbering differs. Workflow stage: SQL view vs Python engine.

**Recommendation.** Publish one naming table in docs/architecture/data-model.md before writing any other doc. Picks: backend/config/; a new hash-locked file per frozen schema version; DSP_STORAGE_DIR with content-addressed storage, and replace as a new row; model_invocations; field_conflicts; document_artifacts; exports; Data model's field keys reconciled with Engines' group keys; Engines' extraction-method list plus the single no-LLM value; 50 MB / 300 pages; reason of at least 10 characters; Data model's migration-per-phase plan; workflow stage computed in Python from database state so it can be unit-tested.
