# Testing

**Current result (2026-12-09):** `pytest`: **336 passed** (271 at the MVP freeze, 43 from the review pass, 22 from the R1–R4/R9 fixes); `ruff check .`: clean.

All tests are deterministic and offline: no network, and no real LLM. LLM behaviour is tested with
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

- Frontend automated tests (Playwright is a Stage 1 item). The frontend is verified by `npm run build` (strict
  TypeScript) and manual use.
- PostgreSQL. It is supported, but no tests have run on it yet.
- Measured accuracy metrics on held-out data. The evaluation harness is a Stage 1 item. **No accuracy figures are
  claimed.**
