# Worked example: pump P-101

This is the end-to-end scenario from the proposal deck, rebuilt as synthetic data. Every value below is either:
- asserted by [`backend/tests/e2e/test_worked_example_p101.py`](../../backend/tests/e2e/test_worked_example_p101.py); or
- given in [`datasets/synthetic/v1/gold/`](../../datasets/synthetic/v1/gold/).

All documents are **SYNTHETIC**. The vendors are not real companies. Values the deck does not give are labelled
demo assumptions (DA-011).

## Inputs (`datasets/synthetic/v1/inputs/`)

| File | Role on upload | What matters |
|---|---|---|
| `PDS_P-101.xlsx` | `pds` | `Sheet1!B14` "Rated flow", `C14` **528**, `D14` **USgpm**; seal plan 53B; motor 30 kW IP55 |
| `ProjectSpec_P-101.pdf` | `project_spec` | "Hydrostatic test … 1.5 × MAWP". It also restates rated flow 120 m³/h, which **agrees** with 528 USgpm within stated precision, so there is no false conflict |
| `MaterialSpec_P-101.pdf` | `material_spec` | Casing **ASTM A216 Gr. WCB** on a page headed "DEMONSTRATION ASSUMPTION DA-002 – SYNTHETIC", so the requirement has a real source link |

`PDS_P-101.pdf` holds the same data as a text PDF, for the PDF path.

## Step 1: Extraction and normalisation

- Rated flow: original `528` `USgpm`, from `PDS_P-101.xlsx › Sheet1!C14`, method `excel_cell`.
- Normalised: 528 × 0.22712470704 = **119.921845317 m³/h** (Pint, Decimal, 12 significant digits). The conversion
  record is stored, and the original is never overwritten.

## Step 2: Draft MDS

- `DRV-FLOW-001` (DA-001) **proposes** 120 m³/h (0 dp, half-up). The engineer must accept or reject the proposal;
  it is never applied silently.
- The casing material comes from the MaterialSpec (DA-002) and is flagged for review.
- The approval gate lists blockers: the pending derivation, plus fields that need review because of low confidence
  or a demo-assumption source.

## Step 3: Review and approval

- The engineer (eng1) reviews or corrects each flagged field, accepts the derivation and submits.
- A different user with the approver role (appr1) approves against the content hash. The result is
  **Revision 1 (Engineer Approved)**, which is immutable. Before "Issue for enquiry", exports carry the watermark
  "DRAFT – NOT FOR VENDOR RELEASE".

## Step 4: Vendor compliance (`datasets/synthetic/v1/offers/`)

| Item | Requirement (Rev 1) | Vendor A offer | Result | Clarification (template, exact) |
|---|---|---|---|---|
| Rated flow | 120 m³/h | 115 m³/h | **Deviating**: "Vendor flow is 4.17% below the required rated flow" | Please confirm 120 m³/h at rated head or submit a revised performance curve. |
| Seal plan | Plan 53B | Plan 53A | **Deviating** | Please confirm Plan 53B can be supplied, or justify Plan 53A. |
| Casing material | ASTM A216 Gr. WCB | "Casing design: radially split" (not a material) | **Missing** | Please state the casing material and grade offered. |
| Hydrotest | ≥ 1.5 × MAWP | "as per manufacturer's standard", with no value | **Unclear** | Please state the hydrotest pressure in bar g. |
| Motor | 30 kW, IP55 | 30 kW, IP55 | **Compliant** | No clarification needed. |

Results for the other vendors:

| Vendor | Rated flow | Seal | Casing | Hydrotest | Motor | Why |
|---|---|---|---|---|---|---|
| B (xlsx) | Compliant | Compliant | Compliant | Compliant | **Deviating** | IP54 ≠ IP55; minor |
| C (pdf) | Compliant | Compliant | **Deviating** | **Unclear** | Compliant | 530 USgpm ≥ 120 m³/h; CF8M ≠ WCB; "30 bar g" with no MAWP stated |
| D (pdf) | **Unclear** | **Unclear** | **Unclear** | Compliant | Compliant | "approx.", "or equivalent", "cast steel" are hedged or vague (D26, DA-017) |

Each Deviating item creates a deviation-register row with a **proposed** severity (DA-009): flow, seal, casing and
hydrotest major; motor minor. An engineer must confirm each severity.

## Step 5: Technical Bid Evaluation (DA-010)

Weights: technical compliance 50, deviation 30, completeness 20. Severity weights: major 0.6, minor 0.3.
Completeness credit for Unclear: 0.5.

| Vendor | TC | DS | CO | **Total** | Rank (after confirmation) |
|---|---|---|---|---|---|
| A | 20.00 | 76.00 | 70.00 | **46.80** | 4 |
| B | 80.00 | 94.00 | 100.00 | **88.20** | 1 |
| C | 60.00 | 88.00 | 90.00 | **74.40** | 2 |
| D | 40.00 | 100.00 | 70.00 | **64.00** | 3 |

How the formulas work, using Vendor A:
- TC = 100 × 1/5 = 20.
- DS = 100 × (1 − (0.6 + 0.6)/5) = 76.
- CO = 100 × (1 + 1 + 0 + 0.5 + 1)/5 = 70.
- Total = 0.5×20 + 0.3×76 + 0.2×70 = 46.80.

Until every compliance result and every deviation severity is confirmed by an engineer, the TBE shows
**Provisional** and **no ranks** (P13). The TBE then needs a submitter and a different approver. It is a
**technical evaluation only, not a commercial selection**.

## Seeded-issue variants (`datasets/synthetic/v1/variants/`)

| File | Expected behaviour |
|---|---|
| `PDS_P-101_conflict_ProjectSpec.pdf` (upload with the xlsx PDS) | Design pressure 16 vs 18 bar g → a conflict an engineer must resolve, with a reason |
| `PDS_P-101_missing.xlsx` | Seal plan missing → required-field blocker |
| `PDS_P-101_ambiguous_units.xlsx` | Bare "gpm", and a pressure with no g/a basis → ambiguous, not converted |
| `PDS_P-101_unit_swap.xlsx` | cSt on a dynamic-viscosity field → incompatible (D30) |
| `PDS_P-101_scanned.pdf` | Image-only page → "no text layer (scanned)" warning; OCR is not in the MVP |
