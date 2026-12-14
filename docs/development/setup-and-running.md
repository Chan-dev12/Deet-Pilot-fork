# Setup and running

These commands were verified on Windows 11 with Git Bash, Python 3.12.10 and Node 26 / npm 11. On Linux or macOS,
replace `.venv/Scripts/python` with `.venv/bin/python` and `py -3.12` with `python3.12`.

## Fastest path: one command

```bash
scripts/demo.sh            # from the repo root, in Git Bash (Windows) or any shell (Linux/macOS)
```

It creates `backend/.venv` if needed, installs the backend, builds the frontend, runs `setup-demo` (database,
users `eng1` and `appr1`, empty project DSP-DEMO) and starts the app on **http://localhost:8000**: the UI and the
API on one port. On the first run it asks for the demo users' password (or set `DSP_NEW_PASSWORD`). Re-running
skips what is already done; `scripts/demo.sh --rebuild` reinstalls and rebuilds. Verified on Linux; not yet run on
Windows.

The sections below are the same steps by hand, plus the development setup (hot reload on :5173).

## Prerequisites

| Tool | Version | Required? |
|---|---|---|
| Python | 3.12 | yes |
| Node.js + npm | ≥ 22 | yes (frontend) |
| Ollama | any recent | optional: enables local AI extraction. Without it, the labelled no-AI fallback is used |
| Docker | any recent | optional: only for PostgreSQL |

## 1. Backend

```bash
cd backend
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"

.venv/Scripts/python -m app.cli setup-demo              # = init-db + eng1/appr1 + empty demo project (re-runnable)
# or step by step:
.venv/Scripts/python -m app.cli init-db                 # SQLite at backend/var/datasheet_pilot.db + rule catalogue
.venv/Scripts/python -m app.cli create-user --username eng1  --role engineer --display-name "Engineer"
.venv/Scripts/python -m app.cli create-user --username appr1 --role approver --display-name "Approver"
.venv/Scripts/python -m app.cli create-demo-project     # empty project DSP-DEMO with tag P-101 (no data)
.venv/Scripts/python -m app.cli gen-demo-data           # (re)generates datasets/synthetic/v1 (deterministic)

.venv/Scripts/python -m uvicorn app.main:app --port 8000   # API docs: http://localhost:8000/docs
```

If `frontend/dist` contains a build (`npm run build`), the same server also serves the UI at
http://localhost:8000 (D35). Set `DSP_SERVE_FRONTEND=false` to turn that off.

- `create-user` prompts for the password. For scripts, pass `--password` or set `DSP_NEW_PASSWORD`. There are no
  default users or passwords.
- The **approver must be a different user from the engineer who submits**. Create at least one engineer and one
  approver to walk the whole workflow.
- Roles: `viewer` (read only), `engineer`, `approver` (engineer rights plus approval), `admin`.

## 2. Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 — proxies /api to http://127.0.0.1:8000
npm run build      # type-check + production build into frontend/dist
```

## 3. Configuration (`DSP_*` environment variables, optional)

Copy [`.env.example`](../../.env.example) to `backend/.env`.

| Variable | Default | Meaning |
|---|---|---|
| `DSP_DATABASE_URL` | SQLite in `backend/var/` | e.g. `postgresql+psycopg://dsp:dsp@127.0.0.1:5432/datasheet_pilot` |
| `DSP_STORAGE_DIR` | `backend/var/storage` | Uploaded files and exports (content-addressed) |
| `DSP_MAX_UPLOAD_MB` | 50 | Upload limit |
| `DSP_LLM_BASE_URL` | `http://127.0.0.1:11434` | Ollama endpoint. Only hosts in `DSP_LLM_ALLOWED_HOSTS` (loopback) are allowed |
| `DSP_LLM_MODEL` | *(empty)* | Empty means AI is off. The UI then shows "Pattern check (no AI)" and "Rule-based extraction (no AI)" |
| `DSP_JOBS_INLINE` | false | Run jobs synchronously (the tests set this to true) |

## 4. Optional: local AI with Ollama

```bash
ollama serve
ollama pull qwen3:4b          # fits a 6 GB GPU; any local model with JSON-schema output works
DSP_LLM_MODEL=qwen3:4b .venv/Scripts/python -m uvicorn app.main:app --port 8000
```

The top bar shows "Local AI (qwen3:4b)" when the model is reachable. What the model does:
- It is used only for fields the deterministic matcher did not find.
- Each of its answers is verified against the cited row, down to the exact number and unit.
- It can never decide a numeric, code or material compliance result.

To use a rented GPU, reach it through an SSH tunnel (`ssh -L 11434:localhost:11434 gpu-host`). Remote hosts are
refused by design (D24).

## 5. Optional: PostgreSQL 17

```bash
docker compose up -d db
.venv/Scripts/python -m pip install -e ".[postgres]"
export DSP_DATABASE_URL=postgresql+psycopg://dsp:dsp@127.0.0.1:5432/datasheet_pilot
.venv/Scripts/python -m app.cli init-db
```

The models and the Alembic baseline are portable, and `DecimalText` maps to `NUMERIC(38,12)` on PostgreSQL.
**Status: not yet verified on PostgreSQL**, because the Docker daemon was not running on the development machine
(see [status.md](../project-management/status.md)).

## 6. Quality checks

```bash
cd backend && .venv/Scripts/python -m pytest -q && .venv/Scripts/python -m ruff check .
cd frontend && npm run build
# optional, after the build: the whole demo in a browser (see docs/evaluation/testing.md)
cd backend && DSP_UI_E2E=1 .venv/Scripts/python -m pytest tests/ui
```

## 7. Resetting the local demo

```bash
cd backend
rm -f var/datasheet_pilot.db* && rm -rf var/storage
.venv/Scripts/python -m app.cli setup-demo  # database, users and demo project again
```

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `401 Not authenticated` in the UI | The session expired (12 h) or the backend restarted with a fresh DB. Log in again. |
| Upload refused: ".xls or encrypted Office files are not supported" | Save as `.xlsx`. Legacy `.xls` is a Stage 1 item. |
| Warning "Page N has no text layer (scanned)" | The PDF page is an image. OCR is not in the MVP; enter the values manually in Engineer Review. |
| Blank page or 404 at http://localhost:8000 | No frontend build yet. Run `npm run build` in `frontend/` (or `scripts/demo.sh`), or use `npm run dev` on :5173. |
| `database is locked` | Two servers are using one SQLite file. Run a single uvicorn process, or use PostgreSQL. |
