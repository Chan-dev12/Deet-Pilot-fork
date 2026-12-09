# DataSheet Pilot

**AI-assisted PDS → MDS → vendor compliance → Technical Bid Evaluation for centrifugal pumps.**
Techgium academic proof of concept. MVP (Stage 0). All demo data is synthetic.

**Judges: start with [docs/JUDGES-README.md](docs/JUDGES-README.md)**, which covers the problem, the workflow and
a 10-minute demo script.

## What it does

1. Reads a Process Data Sheet and project specs (xlsx / text PDF) into source-linked, unit-normalised fields.
2. Drafts a Mechanical Data Sheet that an engineer reviews and a different person approves.
3. Checks vendor offers against the approved MDS: Compliant / Deviating / Missing / Unclear, with evidence.
4. Produces clarifications, a deviation register and a configurable TBE (provisional until confirmed), with
   Excel/PDF exports.

Numbers are computed deterministically (Pint + `Decimal`), never by AI. The optional local LLM (Ollama, localhost
only) can only point at text. Every change is audited.

## Quick start

```bash
cd backend
py -3.12 -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m app.cli init-db
.venv/Scripts/python -m app.cli create-user --username eng1 --role engineer
.venv/Scripts/python -m app.cli create-user --username appr1 --role approver
.venv/Scripts/python -m app.cli create-demo-project
.venv/Scripts/python -m uvicorn app.main:app --port 8000

cd ../frontend && npm install && npm run dev       # http://localhost:5173
```

Tests: `cd backend && .venv/Scripts/python -m pytest -q`. Details:
[docs/development/setup-and-running.md](docs/development/setup-and-running.md).

## Repository

| Path | Contents |
|---|---|
| `backend/` | FastAPI app: `api` → `services` → pure `engines`; YAML domain config; tests |
| `frontend/` | React 19 + TypeScript + Vite + Tailwind v4 SPA |
| `datasets/synthetic/v1/` | Generated P-101 demo documents and gold answers |
| `docs/` | Documentation ([index](docs/README.md)); the [decision log](docs/project-management/decision-log.md) is the source of truth |
| `AGENTS.md` | Rules for AI coding agents working on this repo |

Status: [docs/project-management/status.md](docs/project-management/status.md) ·
Roadmap: [docs/project-management/product-roadmap.md](docs/project-management/product-roadmap.md)
