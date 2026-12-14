# Testing

**Current result (2026-12-14):** `pytest`: **347 passed, 1 skipped** (271 at the MVP freeze, 43 from the review pass, 22 from the R1–R4/R9 fixes, 11 from the prototype pass; the skipped test is the opt-in browser test); `ruff check .`: clean. Browser test: passed 3 of 3 runs.

All tests are deterministic and offline: no network, and no real LLM. The browser test runs only on request and talks only to a local server it starts itself. LLM behaviour is tested with
`tests/fakes/llm.py` and `httpx.MockTransport`.

| Suite | Tests | What it proves |
|---|---|---|
| `tests/unit/units` | 47 | Golden conversions, all hand-computed: 528 USgpm → 119.921845317 m³/h; 10 bar g → 145.037737730 psig; 40 °C → 104 °F; 30 kW → 40.2306627 hp(mech) with a policy; 2 in → 50.8 mm; 85 m → 278.871391 ft. Ambiguity rules: bare gpm, bare HP, missing basis, wrong basis, wrong dimension, decimal comma. |
| `tests/unit/ingestion` | 10 | File-type detection and rejection (`.xls`/OLE, macro workbooks, encrypted PDF). xlsx row model with merged cells. PDF tables and text lines with bboxes. Scanned-page detection. |
| `tests/unit/extraction` | 63 | Exact-label matcher (longest label, role filter, "Casing design" ≠ casing material). Value parsing (seal plans, IP codes, "1.5 × MAWP"). LLM grounding at token level ("12" inside "120 m³/h" is rejected). No-AI fallback. Confidence factors. Conflict detection by stated-precision intervals. |
| `tests/unit/llm` | 24 | Egress allowlist (loopback only), the Ollama request format, and provider selection and status labels. |
| `tests/unit/rules` | 17 | VAL-* pass/fail/not-evaluable. Proposed rules never run. DRV-FLOW-001 proposes 120 m³/h only for converted values. |
| `tests/unit/mds` | 3 | Candidate choice and a stable content hash. |
| `tests/unit/compliance` | 55 | All four classes for every item. Hedges and negations. The evidence predicate. The stated-precision guard (numeric_min and numeric_equal). Combined seal plans. Disagreeing offer values, unlisted grades and factor-vs-ratio conflicts (review R1–R4). P-101 vendors A–D. |
| `tests/unit/clarifications` | 6 | Exact deck sentences. "No clarification needed." when compliant. Fallbacks. |
| `tests/unit/tbe` | 12 | Formulas and the fixtures A 46.80 / B 88.20 / C 74.40 / D 64.00. Weight validation. W = 0 is not evaluable. |
| `tests/unit/exports` | 22 | Sheets and sections. Watermark present when and only when the export is a draft. The 9 TBE sections in order. The provisional banner hides ranks. Unicode (m³/h, ≥, ×) survives in the PDFs. |
| `tests/unit/demo_data` | 23 | Byte-identical regeneration. PDS cell B14/C14/D14. Every gold locator re-read from the generated files. |
| `tests/unit/test_content_disposition.py` | 4 | Download headers are valid for any file name: an ASCII fallback plus the exact UTF-8 name in `filename*` (review R9). |
| `tests/integration` | 3 | Audit rows cannot be updated or deleted. 401 responses as problem+json. Roles and request validation. |
| `tests/e2e` | 4 | The whole P-101 workflow through the HTTP API (below). Offers need an approved MDS. Unsupported uploads are rejected. |
| `tests/integration/test_spa.py` | 6 | The built frontend is served on the API port: client routes fall back to the app page, hashed assets are cached, `/api/*` and `/openapi.json` are never shadowed, files outside the build are not served, and nothing is mounted without a build. |
| `tests/integration/test_cli_setup_demo.py` | 5 | `setup-demo` creates the two users (audited) and the empty project, the users can log in, re-running changes nothing, and a short password is refused before anything is written. |
| `tests/ui/test_p101_browser.py` (opt-in) | 1 | The 10-minute P-101 demo in a real browser, as an engineer and a separate approver: uploads, extraction values and source, review gate and derivation, separation of duties, the exact compliance counts for A–D, exact clarification and deviation text, a provisional and unranked TBE (46.80 / 88.20 / 74.40 / 64.00), confirmation of 20 results and 4 severities, ranks B, C, D, A, PDF and Excel downloads, and no browser console errors. |

## The P-101 end-to-end test (`tests/e2e/test_worked_example_p101.py`)

It runs the real API (FastAPI TestClient, a fresh SQLite database, jobs inline, no LLM) on the generated synthetic
documents. On every successful mutating request it asserts that **an audit row was written**. It checks:

1. Rated flow is extracted from `PDS_P-101.xlsx` cell `Sheet1!C14` as `528 USgpm`, normalised to
   `119.921845317 m³/h`. There is no conflict with the project specification's "120 m³/h".
2. Draft 1 proposes `DRV-FLOW-001` → `120 m³/h`, takes the casing material from `MaterialSpec_P-101.pdf` (DA-002)
   and the hydrotest `1.5 × MAWP` from the project spec.
3. The approval gate blocks submission until the engineer accepts the derivation and reviews every flagged field.
   A viewer cannot edit. A wrong content hash cannot be approved. A different approver approves. The approved
   revision is then immutable.
4. Four vendor offers produce exactly:

   | Vendor | Expected results |
   |---|---|
   | A | Deviating / Deviating / Missing / Unclear / Compliant, with the 5 exact deck clarification sentences and the explanation "Vendor flow is 4.17% below the required rated flow" |
   | B | C / C / C / C / D |
   | C | C / C / D / U / C |
   | D | U / U / U / C / C |

5. The TBE is **provisional and unranked** at first, with totals A 46.80 / B 88.20 / C 74.40 / D 64.00. After the
   engineer confirms every result and severity it ranks B, C, D, A. The submitter cannot approve; a second person
   approves.
6. Every export opens:
   - MDS pdf with the DRAFT watermark before issue;
   - MDS xlsx after issue;
   - compliance matrix;
   - registers;
   - TBE pdf with the 9 sections in order;
   - TBE xlsx.

## Live verification

On 2026-12-09 the same flow was run against a live `uvicorn` server, with the background-thread job runner and
polling. The results were identical.

## Not yet covered

- Frontend tests beyond the P-101 happy path: viewer/role errors, the Correct / Mark N/A / Choose source dialogs,
  conflict resolution and TBE approval in the browser (walked by hand on 2026-12-14, not automated). There are no
  component-level frontend tests.
- PostgreSQL. It is supported, but no tests have run on it yet.
- Measured accuracy metrics on held-out data. The evaluation harness is a Stage 1 item. **No accuracy figures are
  claimed.**

## Running the browser test

It needs a frontend build and a Chromium-family browser. It is skipped unless `DSP_UI_E2E=1`.

```bash
cd frontend && npm run build
cd ../backend && .venv/Scripts/python -m pip install -e ".[dev,ui-test]"
.venv/Scripts/python -m playwright install chromium      # or set DSP_UI_BROWSER to an installed Chrome
DSP_UI_E2E=1 .venv/Scripts/python -m pytest tests/ui
```
