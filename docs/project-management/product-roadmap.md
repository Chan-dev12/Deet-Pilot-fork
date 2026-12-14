# Product roadmap: from MVP to product

This document describes how DataSheet Pilot grows from the current **MVP** (Stage 0) into a product engineering
companies can deploy (Stages 1–3). It covers the target, the exit criteria, the risks and the architecture changes for
each stage. The 12-week academic plan is Stage 1; Stages 2 and 3 describe the product ambition beyond the POC.

Decisions referenced (D-nn, DA-nnn, OQ-nn) are in [decision-log.md](decision-log.md). The current state of each workflow
step is in [status.md](status.md).

```mermaid
flowchart LR
  S0["Stage 0<br/>MVP<br/>(this build)"] --> S1["Stage 1<br/>POC completion<br/>(12 weeks, M1–M4)"]
  S1 --> S2["Stage 2<br/>Pilot product<br/>(1–2 client pilots)"]
  S2 --> S3["Stage 3<br/>Commercial product"]
```

## Guiding principles (they hold in every stage)

1. **The engineer approves.** No stage automates approval, conflict resolution or vendor selection.
2. **Numbers are deterministic.** The LLM reads free-text clauses only; units, comparisons and scores are code.
3. **Every value has a source.** Traceability coverage must stay at 100 % in every release.
4. **Self-hosted AI.** Client documents never leave the client's infrastructure.
5. **No invented engineering.** Rules, tolerances and weights come from mentor- or client-approved sources and are
   versioned. Demonstration assumptions are always labelled.

---

## Stage 0: MVP (current)

**Target.** Demonstrate the complete workflow (PDS → MDS → engineer approval → vendor compliance → clarifications,
deviation register → TBE) on the synthetic P-101 example. It must be honest about what is AI, what is rule-based and
what is a demonstration assumption.

**Delivered** (see [status.md](status.md) for the verified state):

| Area | What is delivered |
|---|---|
| Input and extraction | Excel and text-PDF ingestion into one row model, with cell-, line- and bbox-level provenance. Deterministic label/synonym extraction, Pint unit normalisation with ambiguity detection, and confidence scoring. Conflicts are detected across documents. |
| MDS | Draft MDS with derivation proposals (DRV-FLOW-001: 528 USgpm → 120 m³/h). Engineer review (correct, mark N/A, choose source, accept/reject derivation), an approval gate, a separate approver, immutable approved revisions, and issue for enquiry. |
| Vendor evaluation | Vendor compliance on five configured checks, with hedge/negation handling, evidence quotes and engineer confirm/override. Template clarifications use the exact deck wording. The deviation register has engineer-confirmed severities. |
| TBE | A configurable TBE that stays provisional and unranked until confirmed, with approval. |
| Exports and audit | Exports as xlsx and pdf, with DRAFT watermarks. An append-only audit log. |
| Interface and AI | A 13-section web UI. A local LLM (Ollama) is optional; without it the system says "Pattern check (no AI)". |

**Exit criteria (all met when Stage 0 is declared done).**
- The P-101 end-to-end test is green, covering the exact deck classes and clarification strings and the TBE totals
  46.80 / 88.20 / 74.40 / 64.00.
- The UI walks all 17 success steps of the brief on the synthetic data.
- Every demo behaviour is labelled. There is no hardcoded result anywhere.

**Known limits.**
- No OCR, no `.xls`, no customer MDS templates.
- Only 5 active compliance checks; every rule and tolerance is a demonstration assumption.
- SQLite by default.
- No measured accuracy metrics yet.

---

## Stage 1: POC completion (12-week academic plan)

### Stage 1, first item: review backlog from the MVP code review (2026-12-09)

Two independent reviews of the MVP found the issues below. Each one was reproduced by running code, except where it
says "read". The fix pass was stopped early so the demo could be frozen. Rows marked *landed* went in with tests,
and all tests pass, but no second reviewer has verified them yet.

| # | Area | Finding | State |
|---|---|---|---|
| R1 | Compliance engine | Material check returns Compliant when the required grade appears anywhere in the text ("A216 WCC, impeller WCB") | landed (D34: unlisted grade-like text gives Unclear) |
| R2 | Compliance engine | Hydrotest: a stated "1.5 × MAWP" wins over a contradicting test pressure / MAWP ratio | landed (D34: disagreement gives Unclear, `CLR-HYDRO-005`) |
| R3 | Compliance engine | Numeric and code checks read only the first candidate and ignore `multiple_values` flags; disagreeing values must give Unclear | landed (D34, all five check methods, `CLR-GEN-005`) |
| R4 | Compliance engine | `numeric_equal` lacks the D27 stated-precision guard ("40 HP" vs 30 kW) | landed |
| R5 | Compliance engine | The hedge/negation lexicon scans the whole quote rather than the value clause ("…; NPSHr approx. 3 m" masks a flow shortfall) | open |
| R6 | Compliance engine | An advisory LLM answer is labelled `method = llm` (read); seal-plan parsing differs between extraction and compliance | open |
| R7 | Extraction | D29: when a shared label parses cleanly for both fields, neither is flagged; LLM candidates point at the label cell (read) | open |
| R8 | Documents | Removing a document while its extraction is queued brings it back when the job finishes | open |
| R9 | Downloads | Non-Latin-1 file names (e.g. "P–101") cause a 500 in Content-Disposition | landed (RFC 5987 `filename*`) |
| R10 | Uploads | The 50 MB limit is checked only after the body is spooled; no xlsx zip-bomb cap | open |
| R11 | Audit | Missing `project_id` on conflict rows; no `before` on conflict resolution; the override audit row omits the deviation change | open |
| R12 | MDS history | Snapshots and the content hash omit the verbatim original and the provenance fields | partial: check |
| R13 | Units | A case-insensitive alias read "mPa" as MPa and "mW" as MW | landed |
| R14 | Parsing | "1,500" and "1.500" were silently read by locale; they are now an ambiguous number format | landed |
| R15 | Ingestion | xlsx ignored the cell number format (85 % read as 0.85) | landed |
| R16 | LLM egress | A system or env proxy could carry loopback LLM traffic off the machine; the allowed-host list could include remote hosts | landed |
| R17 | Jobs | Job errors could carry document text; a failed job wrote no audit row | landed |
| R18 | TBE | Approval and ranking on stale data (D33); a configuration could be edited after use; a viewer GET wrote a config row | landed |
| R19 | Compliance service | Labels used the current LLM status instead of the stored model (migration 0002); a run enqueued with no audit row; choose-source accepted superseded values | landed |
| R20 | Process | Returning a submitted TBE to draft (OQ-30) | needs a decision |


**Target.** Turn the MVP into the POC promised in the proposal, with **measured** results on held-out data and
mentor-approved engineering rules.

| Milestone | Scope added to the MVP |
|---|---|
| **M1 – Schema and rules freeze** (weeks 1–3) | The mentor answers the open questions OQ-01 … OQ-29. Each answered DA becomes `mentor_approved` or is replaced. The field schema is frozen at v1.x. Mentor rule summaries (MRS) are encoded as rules; their text is never copied. |
| **M2 – Input coverage** (weeks 3–6) | Scanned-PDF OCR (RapidOCR / PaddleOCR, CPU-capable) as `ocr_text` with per-word bboxes. Optional Docling layout parsing (kept only if the evaluation shows a gain, OQ-28). `.xls` input via conversion. Upload of the customer MDS template with a cell-mapping UI. |
| **M3 – Evaluation harness** (weeks 6–9) | Gold data labelled by someone other than the developer (OQ-25), with a dev/held-out split. Field-level precision/recall, unit-normalisation accuracy, compliance-class accuracy, traceability coverage, clarification relevance and time-per-datasheet. Committed reports under `reports/evaluation/`. LLM prompt and model comparison (e.g. Qwen3 4B vs 8B, on-prem GPU). |
| **M4 – Hardening and demo** (weeks 9–12) | Background worker process. PostgreSQL as the default, with immutability triggers and an INSERT-only audit grant. Per-project roles. Password re-entry at approval. Playwright end-to-end tests (P-101 happy path done 2026-12-14; role, dialog and error paths still to do). Time study with engineers. Final demonstration. |

**Exit criteria.**
- POC targets agreed with the mentor (OQ-01) are **measured** on the held-out split and reported, whether met or not.
- All active rules are `mentor_approved`. The register contains no `demo_assumption` that affects a result.
- At least two real-format, sanitised PDS (OQ-26) are processed end to end.
- Both the deck example and the real-format examples pass the regression suite.

**Risks and mitigations.**

| Risk | Mitigation |
|---|---|
| Mentor answers arrive late | Rules stay labelled DA; the UI shows "demo assumption" until approved. |
| OCR quality on poor scans | Low-confidence flags plus a mandatory review gate. OCR fields are never auto-accepted (OQ-12). |
| A small GPU limits the LLM | The LLM is optional by design; deterministic extraction carries the numbers. |
| Gold-label bias | Independent labeller, frozen before tuning. |

**Architecture changes.**
- `processing_jobs` gets a separate worker (`python -m app.jobs.worker`).
- Postgres-specific triggers are added.
- The extraction stage registry gains `ocr_text` and `docling_table_cell`.
- Template mapping tables are added: `mds_templates` and `template_cell_mappings`.

---

## Stage 2: Pilot product (one or two client pilots)

**Target.** Deploy at one or two engineering contractors on real enquiries for centrifugal pumps, then add a second
equipment type.

| Capability | What it adds |
|---|---|
| Deployment | An on-premises or private-cloud installer (Docker Compose / Helm). GPU inference server (Ollama or vLLM) inside the client network. Backups, retention policy and an air-gapped option. |
| Identity and tenancy | SSO (OIDC/SAML, e.g. Azure AD). Per-project roles and discipline leads. Multi-tenant isolation, or one instance per client. |
| Equipment coverage | The field-schema and rules framework is generalised. Candidates: other rotating equipment (compressors, fans) first, then static equipment (heat exchangers, vessels). Each type has its own schema, rules and compliance items. |
| Template library | Client MDS templates (xlsx/pdf form) with versioned cell mappings. Datasheet families such as API 610-style layouts, using mapping metadata only and never reproducing licensed forms. |
| Vendor round-trip | Issue the clarification register to vendors and record their answers. Re-evaluate on a revised offer while keeping deviation history across offer revisions. Optional vendor portal. |
| Curves and drawings | Engineer-assisted digitisation of performance curves (rated point, NPSHr, efficiency), with each value traced to a page and a point. |
| Integrations | EDMS (document control numbers, transmittals), ERP/procurement (requisitions, vendor master), export to client TBE formats. |
| Analytics | Cycle time per datasheet, review effort, deviation trends per vendor. Shown only as measured, never estimated. |

**Exit criteria.**
- The pilot client signs off accuracy on real enquiries. The measured time saving is reported.
- There are no data-residency or security findings in the client's review.
- A second equipment type passes the same regression and evaluation gates as pumps.

**Risks.**
- Client document variety. Mitigation: a template-mapping UI, and evaluation on each client's sample set before
  go-live.
- Standards licensing. Mitigation: the client supplies its own licensed copies; rules reference clause IDs only.
- Change management. Mitigation: the engineer remains the approver, and the UI explains every number.

**Architecture changes.**
- The engines are split into packages per equipment type with a shared core.
- Object storage (S3-compatible) replaces the local blob store.
- Event outbox for integrations.
- Hash-chained audit log for tamper evidence.
- Configuration admin UI with versioned rule sets and approval workflow for rule changes.

---

## Stage 3: Commercial product

**Target.** A supported product licensed to EPC contractors and owner-operators.

- **Quality system.**
  - A validated release process: an evaluation report per release and a regression suite per equipment type.
  - A documented model-change procedure.
  - Customer-specific acceptance tests.
- **Compliance and security.**
  - ISO 27001 / SOC 2 controls.
  - Penetration testing.
  - Configurable data-retention and deletion policies.
  - Exportable audit evidence.
- **Content.**
  - A library of rules, each one approved by a qualified engineer.
  - Licensed agreements for any standards-derived content.
  - Clients can author their own rules, with review and approval workflow.
- **Commercial features.**
  - Multi-site deployments and usage reporting.
  - Optional commercial-evaluation module, kept strictly separate from the technical evaluation, so the
    technical TBE stays "technical only".
- **Platform.**
  - Horizontal scaling of workers and the inference pool.
  - Model registry with signed model artefacts.
  - Support tooling.

**Exit criteria.**
- Paying customers in production.
- A support SLA.
- Release evaluation reports published to customers.

---

## What changes in the code base, stage by stage

| Concern | Stage 0 (now) | Stage 1 | Stage 2 | Stage 3 |
|---|---|---|---|---|
| Database | SQLite default, PostgreSQL supported | PostgreSQL default + triggers | Managed PostgreSQL, backups | HA PostgreSQL |
| Jobs | In-process thread | Worker process | Worker pool + queue | Autoscaled workers |
| Input | xlsx, text PDF | + OCR, `.xls`, templates | + curves and drawings | + more formats on demand |
| AI | Optional Ollama, grounded; no-AI fallback | Evaluated model choice | On-prem GPU / vLLM | Model registry, signed models |
| Rules | YAML, demo assumptions | Mentor-approved | Client rule sets + admin UI | Certified rule library |
| Auth | Local users, global roles | Per-project roles | SSO, tenancy | Enterprise IAM |
| Audit | Append-only (ORM guard) | DB trigger + grants | Hash chain | Exportable evidence |
| Evidence | Tests on synthetic data | Measured metrics on held-out data | Pilot acceptance | Per-release evaluation reports |
