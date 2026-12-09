# DataSheet Pilot: guide for judges

> **AI-assisted engineering document processing and Technical Bid Evaluation for centrifugal pumps.**
> Techgium academic proof of concept · MVP (Stage 0) · all demo data is synthetic.

## 1. The problem

On a plant project, the engineering steps for every pump tag run as follows:
1. A **Process Data Sheet (PDS)** is turned into a **Mechanical Data Sheet (MDS)**.
2. The MDS is sent to vendors.
3. Each **vendor offer** is checked line by line against the MDS.
4. The checks are summarised in a **Technical Bid Evaluation (TBE)**.

Today this is manual copy-and-compare across Excel and PDF files, and it is slow. Errors happen easily, such as a
unit slip (USgpm vs m³/h) or a missed "or equivalent". Often nobody can trace a number back to where it came from.

## 2. What the MVP does

```mermaid
flowchart LR
  A["1 · Upload PDS + specs<br/>(xlsx / text PDF)"] --> B["2 · Extract & normalise<br/>source-linked values,<br/>Pint + Decimal units"]
  B --> C["3 · Draft MDS → engineer review<br/>→ approval by a different person"]
  C --> D["4 · Vendor compliance<br/>Compliant / Deviating / Missing / Unclear<br/>+ evidence + clarifications"]
  D --> E["5 · Deviation register + TBE<br/>provisional until confirmed,<br/>then ranked; exports"]
```

What makes it trustworthy:

| Principle | How the MVP enforces it |
|---|---|
| **Every value is traceable** | Each value links to its document, sheet/cell or page/row, and the verbatim quote. A value with no source shows as *missing*. |
| **Numbers are never computed by AI** | Unit conversion, comparison, tolerances and scoring run in deterministic Python (Pint + `Decimal`). The local LLM can only point at text. Its answers are verified against the cited row, and it can never decide a numeric result. |
| **Unclear beats guessing** | Bare "gpm", a pressure with no gauge/absolute basis, "approx.", "or equivalent" → **Unclear**, never a guessed value. |
| **Humans decide** | Conflicts are shown side by side and resolved by an engineer with a reason. The MDS is approved by a *different* user with the approver role. Approved revisions are immutable. |
| **Everything is audited** | Every change writes an append-only audit row: who, what, before/after, why. |
| **Honest scores** | TBE scores show **Provisional** with **no ranking** until an engineer has confirmed every result and severity. The TBE is a technical evaluation, not a commercial selection. |
| **Data stays local** | No cloud AI. An optional Ollama model runs on localhost; without it, the app labels itself "Rule-based extraction (no AI)". |

## 3. Ten-minute demo script (pump P-101)

Files are in [`datasets/synthetic/v1/`](../datasets/synthetic/v1/). The full expected values are in
[worked-example-p101.md](product/worked-example-p101.md).

| Min | Do this | You should see |
|---|---|---|
| 0–1 | Log in as **eng1**. Open project **DSP-DEMO** and select equipment **P-101**. | The workflow stages, all not started. The top bar shows the AI mode honestly. |
| 1–3 | **Document Library** → upload `inputs/PDS_P-101.xlsx` (role PDS), `inputs/ProjectSpec_P-101.pdf` (project spec) and `inputs/MaterialSpec_P-101.pdf` (material spec). | Each upload runs as a job and finishes as succeeded. |
| 3–4 | **Extracted Fields** → find *Rated flow*. | `528 USgpm` → `119.921845317 m³/h`, source `PDS_P-101.xlsx › Sheet1!C14`, method `excel_cell`. Click the source to see the highlighted cell. |
| 4–6 | **MDS Generation** → create a draft. Then go to **Engineer Review**. | The gate lists blockers. Accept the derivation `DRV-FLOW-001` → **120 m³/h** (DA-001). Mark the flagged fields reviewed, e.g. casing *ASTM A216 Gr. WCB*, labelled demo assumption DA-002. Submit. |
| 6–7 | Log out. Log in as **appr1** and approve. | "Revision 1 (Engineer Approved)". It can no longer be edited. Before issue, exports carry the watermark "DRAFT – NOT FOR VENDOR RELEASE". |
| 7–8 | **Vendor Compliance** → upload the four `offers/Vendor*_Offer_P-101.*` files and run compliance for each. | Vendor A: **Deviating / Deviating / Missing / Unclear / Compliant**, with evidence quotes. The flow explanation reads "Vendor flow is 4.17% below the required rated flow". |
| 8–9 | **Clarifications** and **Deviation Register**. | The five exact questions for Vendor A, e.g. "Please confirm Plan 53B can be supplied, or justify Plan 53A." Each deviation has a **proposed** severity to confirm. |
| 9–10 | **Technical Bid Evaluation** → create one with the default weights 50/30/20. | **Provisional, unranked**: A 46.80 · B 88.20 · C 74.40 · D 64.00. Confirm the results and severities, and the ranks appear: B, C, D, A. Export the TBE as PDF or Excel. |

Optional: upload `variants/PDS_P-101_conflict_ProjectSpec.pdf` to see a **conflict** (design pressure 16 vs 18 bar g)
that only an engineer can resolve, with a reason.

## 4. What is real, and what is labelled demo

| Real (implemented and tested) | Labelled demo, or limited |
|---|---|
| Parsing xlsx and text PDFs, source locators, label matching | All documents are **synthetic**. No client data is used. |
| Unit conversion and ambiguity detection | Rules, tolerances, severities and TBE weights are **demo assumptions (DA-nnn)** awaiting mentor approval (OQ-nnn) |
| MDS drafting, approval gate, versioning, immutability | The MDS template is a labelled **demonstration template** |
| Compliance decision tree, evidence, clarifications, deviations | Only the 5 deck items are checked; other fields show "not checked" |
| TBE formulas, provisional → ranked, approvals, exports | The local LLM is optional. Without it, the UI says "no AI" |
| Append-only audit, roles, sessions | Scanned PDFs (OCR), `.xls` and uploaded templates are Stage 1 |

**No accuracy figures are claimed.** The 314 automated tests check behaviour; they are not measurements on real data.

## 5. Running it

See [development/setup-and-running.md](development/setup-and-running.md). In short:

```bash
cd backend && py -3.12 -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m app.cli init-db
.venv/Scripts/python -m app.cli create-user --username eng1 --role engineer
.venv/Scripts/python -m app.cli create-user --username appr1 --role approver
.venv/Scripts/python -m app.cli create-demo-project
.venv/Scripts/python -m uvicorn app.main:app --port 8000
cd ../frontend && npm install && npm run dev      # open http://localhost:5173
```

## 6. Path to a product

See [product-roadmap.md](project-management/product-roadmap.md). The stages are:
- **Stage 1:** finish the POC, adding OCR, mentor-approved rules and measured accuracy.
- **Stage 2:** a pilot, adding on-prem GPU, SSO, more equipment types and a vendor clarification round-trip.
- **Stage 3:** a commercial product, adding certification-grade QA and licensed standards summaries.
