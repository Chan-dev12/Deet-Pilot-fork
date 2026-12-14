# AGENTS.md — Operating manual for AI coding agents

This file governs every AI coding agent working in this repository. Claude Code reads it through `CLAUDE.md`.
A direct instruction from a human team member takes precedence over this file. If following one means departing
from this file, add an entry to [`docs/project-management/decision-log.md`](docs/project-management/decision-log.md).
**Keep this file current:** when commands, layout or rules change, update it in the same change.

## 1. What this product is

DataSheet Pilot is an AI-assisted engineering document processing and Technical Bid Evaluation (TBE) platform for
**centrifugal pumps only**. It:

1. turns a Process Data Sheet (PDS) into a Mechanical Data Sheet (MDS);
2. has an engineer review and approve the MDS;
3. checks vendor offers against the approved MDS;
4. produces a compliance matrix, clarification questions, a deviation register and a configurable TBE.

It is an academic proof of concept for Techgium (4 people, 12 weeks). It is **not** a chatbot, a PDF converter or a
CRUD dashboard. Engineering accuracy, traceability and human accountability come before features. The TBE is a
**technical evaluation only**, not a commercial selection.

**Current state:** MVP build (Stage 0 of [`docs/project-management/product-roadmap.md`](docs/project-management/product-roadmap.md)).
See [`docs/project-management/status.md`](docs/project-management/status.md) for what works today.

## 2. Sources of truth (read before non-trivial work)

1. [`docs/project-management/decision-log.md`](docs/project-management/decision-log.md): decisions D1–D25, the demo
   assumptions register (`DA-nnn`), the open questions for the mentor (`OQ-nnn`) and the naming table.
   **This log wins over every other document.**
2. [`docs/reference/build-brief.md`](docs/reference/build-brief.md): the original functional brief, verbatim and frozen.
3. [`docs/product/overview.md`](docs/product/overview.md): the proposal deck restated (the deck itself is private).
4. [`docs/design/`](docs/design/): archived in-depth design passes. They are background reading and are superseded
   where the decision log differs.
5. The code and `backend/config/`.

## 3. Non-negotiable principles

- **P1 Provenance.** Every extracted or populated value carries a source reference: the document, then sheet and cell
  or page/table/row/bbox, then the verbatim quoted text. A value without a source is `missing`, `not_applicable`
  (with a reason) or a `manual_entry` (with the user and a reason).
- **P2 Deterministic numbers.** Unit conversion, comparison, tolerances, rounding and scoring happen in Python
  (Pint + `Decimal`) in `backend/app/engines/`. The LLM never does any of the following:
  - calculate, convert, compare or score;
  - approve anything;
  - choose between conflicting values.

  The LLM returns only verbatim text spans, locators and classifications of free-text clauses.
- **P3 Unclear over guessing.** An ambiguous unit, pressure basis, wording or piece of evidence gives `unclear`.
  No evidence gives `missing`. Never fill a gap with a plausible value.
- **P4 No silent conflict resolution.** Keep and show every conflicting value with its source. Only an engineer
  resolves a conflict, and must give a reason.
- **P5 Originals are immutable.** Never overwrite uploaded files, `original_value`, `original_unit` or source
  references. Store normalised values separately, with a conversion record. Never convert when the unit or the
  gauge/absolute basis is ambiguous.
- **P6 Human approval.** Only a user with the approver role can approve an MDS revision. Approval is an explicit
  action, runs in one transaction, and the approver must not be the person who submitted. Approved revisions are
  immutable. Vendor compliance needs an approved revision. Nothing is released automatically, and AI never
  approves anything.
- **P7 Audit everything.** Every state-changing service function writes an `audit_logs` row in the same transaction:
  actor, action, entity, before/after, reason and timestamp. Overrides need a reason.
- **P8 Local AI only.** LLM calls go only to self-hosted endpoints through `backend/app/llm/`, which enforces an
  egress allowlist of localhost hosts. Never add SDKs or calls for third-party LLM APIs. No telemetry, no CDNs.
- **P9 No invented engineering.** Never invent requirements, thresholds, tolerances, material grades or scoring
  formulas. Anything that needs judgement becomes a labelled, editable demo assumption (`DA-nnn`) and an open
  question (`OQ-nnn`) in the decision log. Every rule carries an `approval_status`, and `proposed` rules never run.
- **P10 Standards licensing.** Never reproduce text from API 610, API 682, ASME B73.1 or any other licensed standard.
  Rules may only reference mentor-approved summaries by id (`MRS-nnn`).
- **P11 Honest product.** Product code contains none of the following:
  - mock data or hardcoded results;
  - random numbers;
  - fake charts;
  - placeholder buttons.

  Features that are not built are hidden or clearly marked, never faked. When no LLM is available, extraction
  and classification say so in data (`extraction_method = pattern_fallback`) and in the UI
  ("Rule-based extraction (no AI)" / "Pattern check (no AI)"). Replay or fake LLM providers exist **only** under
  `backend/tests/`.
- **P12 Honest reporting.** Never claim a feature works unless it is implemented **and** tested. Never quote a metric
  unless it comes from a committed evaluation report. POC targets are targets, not results.
- **P13 No ranking on unconfirmed data.** TBE scores stay **Provisional** and are never ranked until every compliance
  result and every deviation severity has been confirmed by an engineer.

## 4. Private documentation

`docs/private/` is git-ignored, except its README. It holds the proposal deck and any mentor or NDA material.

- Never copy text from `docs/private/` into committed files, code, tests, prompts or messages. You may reference
  an `MRS-nnn` id and paraphrase only what the mentor approved for publication.
- Never make a file in `docs/private/` a required input to the build, tests or demo. It may be absent.
- Never put real client documents anywhere in the repository. Test and demo data is synthetic and generated.

## 5. Repository map

```
backend/
  app/
    api/v1/        FastAPI routers (HTTP only; RFC 9457 problem+json errors)
    services/      use cases: transactions, authorisation, audit, job runs
    engines/       PURE logic: units, ingestion, extraction, rules, mds, compliance,
                   clarifications, tbe (no SQLAlchemy / FastAPI / app.models imports)
    llm/           provider protocol, Ollama provider, egress guard
    exports/       Excel (openpyxl) and PDF (ReportLab) writers
    models/        SQLAlchemy ORM models
    schemas/       Pydantic API DTOs
    cli.py         init-db, create-user, seed-config, gen-demo-data
  config/          field schema, unit aliases, confidence, rules, compliance items, phrases,
                   clarification templates, TBE defaults (YAML, validated on load)
  alembic/         migrations
  devtools/        synthetic demo-data generator (not shipped)
  tests/           pytest suites (unit, integration, e2e, ui = opt-in browser test); fake/replay LLM
                   providers live here only
frontend/          Vite + React 19 + TypeScript + Tailwind v4 SPA (src/app, src/api, src/components, src/features)
datasets/synthetic/v1/   GENERATED demo documents + gold JSON (regenerate, never hand-edit)
scripts/demo.sh    one-command setup + start
docs/              committed documentation; docs/private/ is local-only
```

## 6. Environment and commands (Windows 11 + Git Bash; also Linux/macOS)

Prerequisites: Python 3.12, Node ≥ 22 with npm. Optional extras:
- Ollama, for local AI extraction (otherwise the no-AI fallback is used and labelled);
- Docker, for PostgreSQL.

```bash
# backend (from repo root)
py -3.12 -m venv backend/.venv                     # Linux/macOS: python3.12 -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -e "backend[dev]"
cd backend
.venv/Scripts/python -m app.cli setup-demo         # init-db + users eng1/appr1 + empty demo project (re-runnable)
.venv/Scripts/python -m app.cli init-db            # creates backend/var/datasheet_pilot.db (SQLite) + seeds config
.venv/Scripts/python -m app.cli create-user --username eng1 --role engineer
.venv/Scripts/python -m app.cli create-user --username appr1 --role approver
.venv/Scripts/python -m app.cli create-demo-project   # empty project DSP-DEMO + tag P-101 (no data)
.venv/Scripts/python -m app.cli gen-demo-data      # regenerates ../datasets/synthetic/v1
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000   # http://localhost:8000/docs
.venv/Scripts/python -m pytest -q                  # must pass before you report done
.venv/Scripts/python -m ruff check .

# frontend
cd frontend
npm install
npm run dev                                        # http://localhost:5173 (proxies /api to :8000)
npm run build                                      # tsc -b + vite build; must pass. The API then also serves
                                                   # the UI at http://localhost:8000 (D35)

# one command: install, build, setup-demo, start on :8000
scripts/demo.sh
# opt-in browser test of the whole P-101 demo (needs a build + `pip install -e "backend[ui-test]"`)
cd backend && DSP_UI_E2E=1 .venv/Scripts/python -m pytest tests/ui

# optional
docker compose up -d db                            # PostgreSQL 17; then set DSP_DATABASE_URL (see .env.example)
ollama serve && ollama pull qwen3:4b               # local LLM; set DSP_LLM_MODEL
```

Use forward-slash or relative paths. Never write absolute machine paths into code, config or the database.

## 7. Architecture rules

- Dependencies flow **api → services → engines**. Engines never import `sqlalchemy`, `fastapi`, `app.models` or
  `app.services`. Engines receive the LLM provider by injection.
- Services own transactions and write the audit row in the same transaction.
- Long work (extraction, compliance runs) is recorded in `processing_jobs` and run by the in-process job runner.
  The UI polls the job. Tests set `DSP_JOBS_INLINE=true`.
- Domain configuration lives in `backend/config/**/*.yaml`, is validated by Pydantic on load, and is versioned.
- Deterministic checks take precedence. An LLM result can never replace a numeric check. For text checks the
  more conservative result wins.
- Uploaded files live under `DSP_STORAGE_DIR` and are served only through authenticated endpoints.

## 8. Conventions

- **Python.** Python 3.12, type hints, ruff (line length 100). Timezone-aware UTC datetimes. UUID primary keys.
  Engineering numbers are `Decimal` (the `DecimalText` column type) and travel as strings in the API, alongside
  the verbatim original text. No `print` in app code, no `random`, no `requests` (use `httpx`).
- **API.** Paths are `/api/v1/...`. Request models use `extra="forbid"`. Enums are lowercase string literals.
- **Frontend.** TypeScript strict. Data goes through TanStack Query hooks. Tailwind v4 CSS-first (`@theme` in CSS,
  no `tailwind.config.js`). Status is always shown as icon + text, never colour alone. Keep components small.
- **Names.** Use exactly the names in decision log §4. Field keys are snake_case (`rated_flow`). Rule ids are
  `VAL-*`, `DRV-*`, `CMP-*` or `CLR-*`. Assumptions are `DA-nnn`; questions are `OQ-nnn`.

## 9. Recipes

- **Add or change a schema field.** Edit `backend/config/field_schema/centrifugal_pump.v1.yaml` (group, key, display
  name, value type, dimension, canonical unit, label synonyms, required, display precision). Then:
  1. Add a DA entry if the field involves judgement.
  2. Update the demo-data generator and gold files, then regenerate.
  3. Add a matcher test that covers at least two label synonyms.
- **Add or change a rule.** Edit `backend/config/rules/*.yaml`, giving an id, a description, a check type, params,
  severity and `approval_status`, plus a `DA-nnn`/`MRS-nnn` reference. Never encode a threshold you were not given.
  Tests cover pass, fail, missing input and unit mismatch.
- **Add a compliance item or check.** Edit `backend/config/compliance/items.yaml`. Implement any new check method
  in `app/engines/compliance/`. Tests cover all four classes, including hedge phrases.
- **Add a unit alias.** Edit `backend/config/units/aliases.yaml`. Ambiguous spellings map to `ambiguous`, never to a
  guess. Add a conversion test with a hand-computed expected value.
- **Add an API endpoint.** Put the router in `api/v1/`, the DTOs in `schemas/` and the logic in a service. Add an
  audit row for mutations and a role dependency. Integration tests cover the call, 401/403 and the audit row.
- **Add a migration.** Change the models, run `alembic revision --autogenerate -m "..."`, review the script by hand,
  then upgrade and downgrade locally.

## 10. Testing obligations

- Every behaviour change ships with tests at the lowest sensible level, starting with an engine unit test.
- `pytest`, `ruff check` and `npm run build` must pass before you report work as done.
- Tests never call a real LLM or the network; use the fake/replay providers in `backend/tests/`.
- The P-101 worked-example end-to-end test must stay green. It expects:
  - exact classes and the exact deck clarification strings;
  - TBE totals A 46.80 / B 88.20 / C 74.40 / D 64.00.
- Never delete or weaken a failing test to get green. Fix the code or report the failure.

## 11. Documentation obligations

- Update the relevant `docs/` page in the same change as the code.
- New engineering judgement means a new `DA-nnn` + `OQ-nnn` in the decision log. New decisions get a dated row there.
- Update [`docs/project-management/status.md`](docs/project-management/status.md) when a workflow step changes state.
- Never edit `docs/reference/build-brief.md`, `docs/design/` (archived) or generated data by hand.

## 12. Honest reporting format

Report work as: **Implemented · Files changed · Tests run (command + result) · Not done / partial · How to verify ·
Next step.** Use these phrases precisely: "implemented and tested", "implemented, not tested", "partial",
"not started".

## 13. Never

- Call or add dependencies for external LLM APIs, or send project or vendor data off the machine.
- Let an LLM produce, convert or compare an engineering number, or approve or resolve anything.
- Hardcode compliance results, scores, dashboard numbers, demo outcomes or confidence values.
- Overwrite original values or files, delete or edit audit rows, or bypass approval/immutability guards.
- Auto-resolve conflicts, auto-approve an MDS, rank unconfirmed TBE scores, or release anything automatically.
- Reproduce licensed standard text, or invent engineering requirements or thresholds.
- Put uploaded documents in public/static paths, or log document contents.
- Commit secrets, `.env`, real client documents or `docs/private/` content.
- Run `git init`, commit or push unless a human asks.
- Leave a visible button that does nothing.

## 14. Stop and ask a human when

- A task needs an engineering value, tolerance, material, formula or rule you were not given.
- The brief, the deck and the decision log conflict in a way the log does not settle.
- A change would alter the approval flow, the audit guarantees or data retention.
- You cannot make the tests pass without changing what they assert.
