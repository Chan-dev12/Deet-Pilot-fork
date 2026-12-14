# Status (as of 2026-12-14)

Stage: **Stage 0 — MVP** (see [product-roadmap.md](product-roadmap.md)). This page is honest by design (P12).
Terms used: "implemented and tested", "implemented, not tested", "partial", "not started".

## Verified on this machine

- `pytest`: **347 passed, 1 skipped** (the skipped one is the opt-in browser test below); `ruff check .`: clean
  (see [testing.md](../evaluation/testing.md)).
- **Browser end-to-end test** (`backend/tests/ui/test_p101_browser.py`, opt-in with `DSP_UI_E2E=1`): the whole
  10-minute P-101 demo through the real UI in Chrome, as two users (engineer and approver), with exact classes,
  clarification text, deviation text, provisional then ranked TBE totals, PDF/Excel downloads and **no browser
  console errors**. Passed 3 of 3 runs on 2026-12-14 (~30 s each).
- The P-101 end-to-end flow also passes through the HTTP API (test).
- `npm run build` (strict TypeScript + Vite) passes.
- `scripts/demo.sh` from an empty database to a running app on one port (http://localhost:8000): verified on
  Linux. **Not yet run on Windows 11 + Git Bash.**

## Workflow steps (the 17 steps of the build brief)

| # | Step | Backend / API | UI |
|---|---|---|---|
| 1 | Create project | implemented and tested | implemented, not tested (walked by hand in a browser, 2026-12-14) |
| 2 | Create equipment tag | implemented and tested | implemented, not tested (walked by hand in a browser, 2026-12-14) |
| 3 | Upload PDS / specs (xlsx, text PDF) | implemented and tested | implemented and tested (browser test) |
| 4 | Extract fields with source references | implemented and tested (deterministic matcher, no-AI fallback; Ollama path tested with fakes) | implemented and tested (browser test) |
| 5 | Show sources (cell / page + quote) | implemented and tested | implemented and tested (browser test checks the cell reference); the source viewer (highlighted cell, PDF page) was walked by hand only |
| 6 | Flag missing / conflicting / low-confidence values | implemented and tested | implemented and tested for flagged values and the review gate (browser test); conflict resolution walked by hand only |
| 7 | Normalise units (Pint + Decimal) | implemented and tested | implemented and tested (browser test) |
| 8 | Generate draft MDS | implemented and tested | implemented and tested (browser test) |
| 9 | Engineer reviews and corrects | implemented and tested | implemented and tested for accept-derivation and mark-reviewed (browser test); Correct / Mark N/A / Choose source dialogs not tested |
| 10 | Approve and version the MDS | implemented and tested (gate, approver ≠ submitter, hash, immutability) | implemented and tested (browser test, incl. submitter cannot approve) |
| 11 | Upload vendor offers | implemented and tested | implemented and tested (browser test) |
| 12 | Compare offer with the approved MDS | implemented and tested (5 active deck checks) | implemented and tested (browser test: exact class counts per vendor) |
| 13 | Evidence per result | implemented and tested | implemented, not tested (walked by hand in a browser) |
| 14 | Clarification questions | implemented and tested (template-only) | implemented and tested (browser test, exact wording) |
| 15 | Deviation register | implemented and tested | implemented and tested (browser test, incl. severity confirmation) |
| 16 | Configurable TBE | implemented and tested (provisional until confirmed, then ranked) | implemented and tested (browser test: provisional and unranked, then ranked B, C, D, A); TBE approval walked by hand only |
| 17 | Export (MDS, matrix, registers, TBE: xlsx/pdf) | implemented and tested | TBE PDF and Excel: implemented and tested (browser test); the other exports downloaded by hand |

"UI implemented, not tested" means the page compiles under strict TypeScript and calls the tested API, but no
automated browser test checks it. Steps marked "walked by hand" were clicked through in Chrome on 2026-12-14.

### Frontend

`npm run build` (strict TypeScript + Vite) passes. All 13 navigation sections are built. The first full browser
walkthrough (2026-12-14) found and fixed: `init-db` failing on a fresh checkout (no `var/` folder), duplicate React
keys in the validation panel, an engineer's tab showing stale approval state (D37), a misleading "Conflict" badge
after resolution, the missing favicon, and a cramped Document Library table. The built UI is now served by the API
on one port (D35).

## Known issues (code review, 2026-12-09)

The three "fix first" compliance findings (R1 material grades in unusual wording, R2 hydrotest factor vs
pressure ratio, R3 multiple disagreeing offer values) are fixed, together with R4 and R9 (D34). None of them
changed the P-101 demo results. The remaining open items are in the review backlog in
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
- Browser tests beyond the P-101 happy path (role errors, review dialogs, conflict resolution, TBE approval).
- Clarification response round-trip (OQ-19).
- Performance-curve digitisation (OQ-27).

**No accuracy metrics are claimed.** No evaluation report exists yet.
