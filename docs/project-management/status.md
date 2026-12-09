# Status (as of 2026-12-09)

Stage: **Stage 0 — MVP** (see [product-roadmap.md](product-roadmap.md)). This page is honest by design (P12).
Terms used: "implemented and tested", "implemented, not tested", "partial", "not started".

## Verified on this machine

- `pytest`: **314 passed**; `ruff check .`: clean (see [testing.md](../evaluation/testing.md)).
- The P-101 end-to-end flow passes through the HTTP API (test). It was repeated by hand against a live `uvicorn`
  server with the background job runner.
- `npm run build` (strict TypeScript + Vite): see the frontend section below.

## Workflow steps (the 17 steps of the build brief)

| # | Step | Backend / API | UI |
|---|---|---|---|
| 1 | Create project | implemented and tested | implemented, not tested |
| 2 | Create equipment tag | implemented and tested | implemented, not tested |
| 3 | Upload PDS / specs (xlsx, text PDF) | implemented and tested | implemented, not tested |
| 4 | Extract fields with source references | implemented and tested (deterministic matcher, no-AI fallback; Ollama path tested with fakes) | implemented, not tested |
| 5 | Show sources (cell / page + quote) | implemented and tested | implemented, not tested (Excel grid with highlighted cell; PDF opened at the page, with the quote) |
| 6 | Flag missing / conflicting / low-confidence values | implemented and tested | implemented, not tested |
| 7 | Normalise units (Pint + Decimal) | implemented and tested | implemented, not tested |
| 8 | Generate draft MDS | implemented and tested | see the frontend section |
| 9 | Engineer reviews and corrects | implemented and tested | implemented, not tested |
| 10 | Approve and version the MDS | implemented and tested (gate, approver ≠ submitter, hash, immutability) | see the frontend section |
| 11 | Upload vendor offers | implemented and tested | implemented, not tested |
| 12 | Compare offer with the approved MDS | implemented and tested (5 active deck checks) | implemented, not tested |
| 13 | Evidence per result | implemented and tested | implemented, not tested |
| 14 | Clarification questions | implemented and tested (template-only) | see the frontend section |
| 15 | Deviation register | implemented and tested | implemented, not tested |
| 16 | Configurable TBE | implemented and tested (provisional until confirmed, then ranked) | see the frontend section |
| 17 | Export (MDS, matrix, registers, TBE: xlsx/pdf) | implemented and tested | via the same pages |

"UI implemented, not tested" means the page compiles under strict TypeScript and calls the tested API. There are
no automated frontend tests yet (Playwright is a Stage 1 item).

### Frontend

`npm run build` (strict TypeScript + Vite) passes. All 13 navigation sections are built, including MDS Generation,
Engineer Review (split view), Vendor Compliance, Clarifications, Deviation Register and TBE. Rows marked "see the
frontend section" above are **implemented, not tested** at UI level: no browser walkthrough has been run.

## Known issues (code review, 2026-12-09)

A code review found engine and hardening issues. The most important open ones:
- a false Compliant on material grades in unusual wording;
- the hydrotest factor vs pressure-ratio conflict;
- multiple disagreeing offer values.

None of them change the P-101 demo results. They are the first Stage 1 item: see the review backlog in
[product-roadmap.md](product-roadmap.md).

## Partial, or deliberately limited

- **Compliance coverage.** Only the 5 deck items have active checks (DA-005). Every other MDS field is listed as
  "not checked — no approved check configured". No other thresholds are invented (P9).
- **AI.** The Ollama provider is implemented and tested with fakes, but **no model was pulled on the development
  machine**, so the live path ran in no-AI mode ("Rule-based extraction (no AI)" / "Pattern check (no AI)").
- **PostgreSQL.** It is supported by the models, the Alembic baseline and `compose.yaml`, but **not verified**,
  because the Docker daemon was not running. SQLite is the verified path.
- **MDS template.** A built-in demonstration template, labelled "DEMONSTRATION TEMPLATE – not an
  industry-approved standard" (OQ-11).
- **Rules and values.** All rules and judgement values are demo assumptions (DA-001…DA-017) awaiting the mentor
  (OQ-01…OQ-29). None are mentor-approved yet.

## Not started (MVP deferrals — decision log §2)

- OCR for scanned PDFs. Scanned pages are detected and flagged.
- Docling.
- Legacy `.xls`.
- Uploaded customer MDS templates.
- A separate worker process.
- PostgreSQL hardening: triggers, grants, hash-chained audit.
- Per-project roles.
- The evaluation harness with measured metrics.
- Playwright.
- Clarification response round-trip (OQ-19).
- Performance-curve digitisation (OQ-27).

**No accuracy metrics are claimed.** No evaluation report exists yet.
