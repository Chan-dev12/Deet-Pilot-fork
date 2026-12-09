# DataSheet Pilot: product overview

## The problem

When a plant needs a new centrifugal pump, the purchaser's process engineer writes a **Process Data Sheet (PDS)**. It
holds the liquid, flows, pressures and temperatures. A mechanical engineer then turns it into a **Mechanical Data
Sheet (MDS)**, which adds construction, materials, sealing, driver and testing requirements, and sends it to vendors.
Each vendor answers with an offer in its own format, and the engineer checks every offer line by line against the MDS.
That check produces:

- a compliance matrix;
- clarification questions to the vendors;
- a deviation register;
- a **Technical Bid Evaluation (TBE)**.

This work is manual, repetitive and error-prone. Values are retyped, units are converted by hand (USgpm, bar g / bar a,
hp), wording such as "or equivalent" is easy to miss, and it is hard to show *where* a number came from.

## What DataSheet Pilot does

DataSheet Pilot is an AI-assisted engineering assistant for **centrifugal pumps** that supports the engineer through
the whole chain:

```mermaid
flowchart LR
  A["1 · PDS Extraction<br/>Excel / PDF → values<br/>with exact source"] --> B["2 · MDS Generation<br/>units normalised,<br/>rules checked"]
  B --> C["3 · Engineer Review<br/>correct, resolve,<br/>approve (2 people)"]
  C --> D["4 · Vendor Compliance<br/>Compliant / Deviating /<br/>Unclear / Missing"]
  D --> E["5 · TBE & Bid Outputs<br/>clarifications, deviations,<br/>configurable scores"]
```

These are the five stages of the workflow, the same five shown in the app's workflow view.

### Design principles

| Principle | What it means in the product |
|---|---|
| Deterministic numbers | Unit conversion (Pint, exact decimals), tolerance checks, rounding and scores are code. The language model never computes or compares a number. |
| The LLM reads text only | A *self-hosted* model (Ollama) may locate values and classify free-text clauses, and every answer is checked against the source text. Without a model the system uses a labelled rule-based fallback ("Pattern check (no AI)"). |
| Full traceability | Every value keeps its original text and unit, its document, the sheet and cell or the page/line/bounding box, the extraction method and a confidence score. |
| Unclear beats guessing | An ambiguous unit (bare "gpm"), missing pressure basis, or hedged wording ("approx.", "or equivalent") gives **Unclear**, never a guess. |
| Human accountability | Conflicts are never resolved automatically. An MDS needs an engineer to submit it and a *different* approver to approve it. Approved revisions are immutable, and every action is audited. |
| Honest scoring | The TBE is a *technical* evaluation only. Scores stay **Provisional**, and are never ranked, until an engineer has confirmed every result and every deviation severity. |

## Worked example (P-101, synthetic)

The proposal's example is reproduced end to end on generated synthetic documents:

- **PDS cell `Sheet1!C14`:** *Rated flow 528 USgpm*.
  - Normalised to 119.92 m³/h.
  - Rule `DRV-FLOW-001` proposes the MDS value **120 m³/h**, and the engineer accepts it.
- **Approved MDS requirements:**
  - rated flow 120 m³/h;
  - API 682 Plan 53B seal;
  - casing material ASTM A216 Gr. WCB (demonstration assumption DA-002);
  - hydrotest 1.5 × MAWP;
  - motor 30 kW IP55.
- **Vendor A offer:**

| Requirement | Vendor A | Result | Clarification |
|---|---|---|---|
| Rated flow 120 m³/h | 115 m³/h | **Deviating** ("Vendor flow is 4.17% below the required rated flow") | Please confirm 120 m³/h at rated head or submit a revised performance curve. |
| Plan 53B | Plan 53A | **Deviating** | Please confirm Plan 53B can be supplied, or justify Plan 53A. |
| Casing material | not stated | **Missing** | Please state the casing material and grade offered. |
| Hydrotest 1.5 × MAWP | "as per manufacturer's standard" | **Unclear** | Please state the hydrotest pressure in bar g. |
| Motor 30 kW IP55 | 30 kW IP55 | **Compliant** | No clarification needed. |

Vendors B, C and D exercise other paths:
- **B:** a minor IP54 deviation.
- **C:** a value stated in USgpm, a different casing grade, and a hydrotest pressure given without a MAWP.
- **D:** hedged wording throughout.

With the default (demonstration) weights 50/30/20 the TBE totals are 88.20 (B), 74.40 (C), 64.00 (D) and 46.80 (A).

A detailed walk-through is in [worked-example-p101.md](worked-example-p101.md).

## Scope

| In the MVP | Later (see [the product roadmap](../project-management/product-roadmap.md)) |
|---|---|
| Centrifugal pumps; Excel and text-PDF input | OCR for scanned PDFs, `.xls`, customer MDS templates |
| 49-field configurable schema (11 groups) | Mentor-approved rules (MRS), more equipment types |
| 5 active compliance checks (the proposal's rows) | Full rule catalogue, vendor clarification round-trip |
| Local users, global roles, append-only audit | SSO, per-project roles, hash-chained audit |
| SQLite (PostgreSQL supported) | PostgreSQL by default, hardened |

Every engineering assumption the MVP needs is labelled as a demonstration assumption (`DA-nnn`) and paired with an
open question for the mentor (`OQ-nn`). See the [decision log](../project-management/decision-log.md).
