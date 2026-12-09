<!--
Design input archived from the 2026-12-08 planning workflow. It is an independent design pass written BEFORE the
MVP decisions. It is kept for depth and rationale; it is not a description of what is built.
Where it conflicts with docs/project-management/decision-log.md, THE DECISION LOG WINS.
Known errata: No git init in this step. Docs live under docs/ with a git-ignored docs/private/ (not docs/archive/). The MVP uses SQLite by default with Postgres optional, an in-process job runner, pip+venv (uv optional) and hand-rolled UI primitives (decision log D2, D3, D21). The 'demo' provider is the generic no-AI pattern fallback, never replayed outputs (D5).
-->

# DataSheet Pilot: Delivery, Developer Environment, Quality and Documentation Plan

Lens: delivery, dev environment, quality, documentation. Sources read: the 10-slide deck `d:\Techgium\09368.pptx.pdf` and the build brief. The repo is currently empty apart from that PDF, and it is not a git repo yet.

---

## 0. Key decisions at a glance

| # | Decision | Why (one line) |
|---|---|---|
| D1 | Modular monolith in a monorepo: `backend/` (FastAPI API plus a worker process from the same codebase), `frontend/` (Vite SPA), `docs/`, `datasets/`, `infra/` | A 4-person, 12-week team cannot afford service boundaries. One deployable keeps transactions simple. |
| D2 | Layers: `api` → `services` → `engines`. Engines have no DB access, are pure, and get the LLM provider injected | Engines can be unit-tested and evaluated without a DB, and the evaluation harness reuses the exact product code. |
| D3 | Python 3.12 managed by **uv** (install it), with a `uv.lock` lockfile and a PEP 621 `pyproject.toml` | Identical environments on 4 Windows laptops and in Docker. It also pins 3.12 even though the py launcher also offers 3.15. `pip install -e .[dev]` stays as a documented fallback. |
| D4 | ruff (lint and format), mypy with the pydantic plugin (strict on engines), pytest with hypothesis | One fast linter. mypy because the pydantic plugin exists and SQLAlchemy 2 `Mapped[]` types check natively. |
| D5 | Background work uses a **Postgres-backed job table plus a worker process** (`SELECT … FOR UPDATE SKIP LOCKED`) | Jobs survive restarts and their status can be shown in the UI. No Redis. BackgroundTasks would run Docling/OCR inside the API process and lose jobs on restart. |
| D6 | Sync SQLAlchemy 2.0 with psycopg 3, Alembic. Tests run on the real Postgres from compose; **no SQLite** | We need JSONB, enums, triggers, partial unique indexes and SKIP LOCKED, so SQLite would not test the real behaviour. |
| D7 | LLM: Ollama's native structured outputs (`format` = JSON Schema, which becomes grammar-constrained decoding), behind a `LlmProvider` protocol. Providers: `ollama`, `openai_compat` (for vLLM later), `demo` (deterministic, labelled "not AI"), `disabled` | With Ollama, Outlines only passes the JSON schema through to this same mechanism, so it adds nothing there. This covers "Outlines or equivalent". ADR-0004 records this, and the mentor is informed (OQ-014). |
| D8 | Default model `qwen3:4b-instruct-2507-q4_K_M`. Plumbing fallback `qwen3:1.7b`. Both set by env var, and the final choice is made by the harness bake-off | A non-thinking 4B model at Q4 is about 2.5 GB, which leaves KV-cache room inside 6 GB of VRAM. |
| D9 | Deterministic-first extraction: a schema label/synonym matcher runs first, then the LLM only for leftovers and free text. Every LLM value must pass a **grounding check** (quote and locator must exist verbatim in the source) | Removes hallucinated values and gives 100% traceability by construction. |
| D10 | PDF parsing: pdfplumber by default (text, tables, bounding boxes). OCR: RapidOCR (onnxruntime, pip only) after rasterising with pypdfium2. Docling is an **optional extra** (`[docling]`, CPU torch) | Tesseract is not installed and Docling pulls in torch. RapidOCR runs on Windows without system packages and returns per-box confidence. |
| D11 | Excel: openpyxl for `.xlsx`, xlrd 2.x for `.xls`. Both are normalised into one `ParsedWorkbook` model | openpyxl cannot read `.xls`. LibreOffice conversion is too heavy. |
| D12 | PDF export with ReportLab; Excel export with openpyxl | WeasyPrint needs GTK/Pango on Windows. ReportLab ships wheels and can produce byte-stable PDFs (`invariant=1`). |
| D13 | Frontend: React 19, TypeScript (strict), Vite 8 (fall back to 7.3.x if `@tailwindcss/vite` peer deps reject 8), Tailwind v4, shadcn/ui, React Router 7 in SPA/data mode, TanStack Query 5, TanStack Table 8, TanStack Virtual, react-pdf (pdf.js), Recharts (TBE breakdown only), react-hook-form with zod, openapi-typescript with openapi-fetch | Current stable versions. Types come from the backend OpenAPI, so enums and DTOs cannot drift. |
| D14 | Auth: local accounts with argon2 password hashes and opaque session tokens in an httpOnly, `SameSite=Strict` cookie (`user_sessions` table). Roles `viewer`, `engineer`, `approver`, `admin` | Sessions can be revoked. pdf.js and file downloads authenticate without tokens in URLs, so documents never get public URLs. |
| D15 | Dev setup on this machine: Postgres in Docker; backend, worker and Vite run natively; Ollama runs natively on Windows with the GPU. A compose `full` profile containerises everything for the demo VM | Native processes give hot reload and debugging, and avoid slow Windows bind mounts and GPU passthrough. |
| D16 | Synthetic data is **generated by code** (seeded) into `datasets/synthetic/v1/` and committed. CI checks that regenerating it gives the same content | Reproducible, can be reviewed, and nothing is a hand-crafted binary. |
| D17 | Root task runner: poethepoet tasks in `backend/pyproject.toml` plus npm scripts in `frontend/` | Works on Windows without `make` or `just`. |
| D18 | One root `AGENTS.md`. `CLAUDE.md` contains only `@AGENTS.md` (an import) | One source of agent rules. No symlinks, which are awkward on Windows. |

---

## 1. Monorepo layout

```
d:\Techgium\
├─ AGENTS.md                    # agent operating manual (Section 9)
├─ CLAUDE.md                    # single line: @AGENTS.md
├─ README.md                    # 1-page: what, quick start, links into docs/
├─ compose.yaml                 # db (default); backend/worker/web (profile: full); ollama (profile: ollama-docker)
├─ .env.example                 # every DSP_* variable, documented, no secrets
├─ .gitattributes  .gitignore  .editorconfig  .pre-commit-config.yaml
├─ .github/workflows/ci.yml
├─ backend/
│  ├─ pyproject.toml  uv.lock  .python-version (3.12)  alembic.ini
│  ├─ alembic/ env.py  versions/0001_baseline.py …
│  ├─ config/                           # version-controlled DOMAIN config (loaded/seeded into DB)
│  │  ├─ field_schema/centrifugal_pump.v1.yaml
│  │  ├─ units/aliases.yaml  units/precision.yaml
│  │  ├─ extraction/confidence.yaml
│  │  ├─ rules/centrifugal_pump.rules.yaml
│  │  ├─ compliance/check_methods.yaml
│  │  ├─ clarifications/templates.yaml
│  │  ├─ tbe/default_weights.yaml
│  │  └─ mds_templates/builtin_demo_template.yaml   # layout spec, rendered with DEMONSTRATION banner
│  ├─ app/
│  │  ├─ main.py                         # create_app(): routers, middleware, error handlers
│  │  ├─ cli.py                          # Typer: seed, export-openapi, create-user, load-config
│  │  ├─ core/  config.py (pydantic-settings, DSP_ prefix) db.py security.py storage.py
│  │  │         logging.py errors.py (RFC 9457 problem+json) request_context.py clock.py
│  │  ├─ models/                         # SQLAlchemy ORM, one module per aggregate
│  │  │  user.py (users, user_sessions)   project.py (projects, equipment)
│  │  │  document.py (documents, processing_jobs)   extraction.py (extracted_fields, source_references, llm_invocations)
│  │  │  rules.py (engineering_rules, validation_results)
│  │  │  mds.py (mds_templates, mds_documents, mds_revisions, mds_field_values, mds_field_changes)
│  │  │  review.py (engineer_reviews, approvals)   vendor.py (vendors, vendor_offers, vendor_extracted_fields)
│  │  │  compliance.py (compliance_results, compliance_overrides)   clarification.py (clarification_questions)
│  │  │  deviation.py (deviation_records, deviation_events)   tbe.py (tbe_configurations, tbe_scores, tbe_score_overrides)
│  │  │  audit.py (audit_logs)   export.py (generated_exports)
│  │  ├─ schemas/                        # Pydantic API DTOs (request models: extra="forbid")
│  │  ├─ api/  deps.py  v1/ auth.py health.py system.py dashboard.py projects.py equipment.py documents.py
│  │  │        extraction.py jobs.py mds.py review.py vendors.py compliance.py clarifications.py
│  │  │        deviations.py tbe.py audit.py settings.py
│  │  ├─ services/                       # use cases: own transactions, authz, audit, enqueue jobs
│  │  │  project_service.py document_service.py extraction_service.py validation_service.py mds_service.py
│  │  │  review_service.py approval_service.py vendor_service.py compliance_service.py
│  │  │  clarification_service.py deviation_service.py tbe_service.py export_service.py
│  │  │  audit_service.py dashboard_service.py workflow_service.py
│  │  ├─ engines/                        # PURE: no DB, no HTTP, deterministic given inputs (+ injected provider)
│  │  │  ingestion/  types.py (ParsedWorkbook, ParsedPdf, Cell, TextLine, TableCell, BBox)
│  │  │              detect.py (magic bytes, text-layer probe) xlsx.py xls.py pdf_text.py pdf_ocr.py pdf_docling.py
│  │  │              locators.py (Sheet1!C14 / "Page 3, Table 2, Row 4" grammar + resolver)
│  │  │  extraction/ schema.py (YAML → per-group Pydantic models) label_matcher.py value_parser.py
│  │  │              llm_extractor.py grounding.py confidence.py demo_extractor.py
│  │  │  validation/ missing.py multi_value.py conflicts.py unit_checks.py low_confidence.py
│  │  │  units/      registry.py (Pint + custom defs) parse.py convert.py pressure_basis.py precision.py
│  │  │  rules/      engine.py registry.py loader.py checks/ (required, positive_quantity, compare_fields, range, enum_match, material_match)
│  │  │  mds/        template.py builder.py validation_report.py versioning.py (diff, content hash)
│  │  │  compliance/ engine.py (orchestration + arbitration) checks/ (numeric_min, numeric_max, numeric_range,
│  │  │              exact_quantity, enum_equal, presence, text_clause_llm, text_clause_demo) matrix.py
│  │  │  clarifications/ generator.py      tbe/ scoring.py explain.py      workflow.py (stage state machine)
│  │  ├─ llm/  provider.py (Protocol + egress guard) ollama.py openai_compat.py demo.py
│  │  │        prompts/ extract_group.v1.j2 classify_clause.v1.j2
│  │  ├─ exports/  mds_xlsx.py mds_pdf.py validation_report_pdf.py tbe_xlsx.py tbe_pdf.py pdf_style.py
│  │  └─ jobs/  queue.py (enqueue/claim/heartbeat) worker.py (__main__) handlers.py (job_type → service fn)
│  ├─ devtools/                          # not shipped in the runtime image
│  │  ├─ demo_data/  __main__.py scenario.py xlsx_writer.py pdf_writer.py scan_sim.py variants.py gold.py determinism.py
│  │  ├─ evaluation/ __main__.py runner.py metrics.py matching.py report.py time_study.py
│  │  └─ docs_gen/   field_schema_md.py rules_md.py
│  └─ tests/  conftest.py  unit/  integration/  e2e/  llm/  fixtures/
├─ frontend/
│  ├─ package.json package-lock.json vite.config.ts tsconfig*.json components.json eslint.config.js
│  ├─ playwright.config.ts  vitest.setup.ts  index.html
│  ├─ e2e/ happy-path.spec.ts
│  └─ src/
│     ├─ main.tsx
│     ├─ app/ router.tsx providers.tsx (QueryClient, Toaster) layout/AppShell.tsx Sidebar.tsx ContextBar.tsx
│     ├─ api/ openapi.json (generated) schema.d.ts (generated) client.ts (openapi-fetch, credentials:'include') errors.ts
│     ├─ components/ui/            # shadcn-generated, never hand-edited except via shadcn CLI
│     ├─ components/common/        # StatusBadge ComplianceBadge FieldStatusBadge ConfidenceMeter SourceRefChip
│     │                            # QuantityCell (original vs normalised) DemoLabel ReasonDialog DataTable
│     │                            # WorkflowStepper JobProgress AuditTimeline EmptyState PageHeader
│     ├─ features/                 # one folder per module: api.ts (query hooks+keys) pages/ components/ types.ts
│     │  dashboard projects equipment documents extraction mds review vendors(compliance)
│     │  clarifications deviations tbe audit settings auth
│     ├─ lib/ format.ts (numbers, units, dates) cn.ts
│     └─ styles/index.css          # Tailwind v4 @import + @theme tokens
├─ datasets/synthetic/v1/          # generated, committed (Section 5)
├─ reports/evaluation/             # harness outputs; milestone runs committed, _scratch/ ignored
├─ infra/ docker/backend.Dockerfile docker/web.Dockerfile nginx/default.conf postgres/init/01-create-test-dbs.sql
├─ storage/                        # gitignored local document store (DSP_STORAGE_DIR)
└─ docs/                           # internal documentation (Section 8)
```

**Layering rules** (enforced in review, and by import-linter in CI from Phase 2):
- `api` only parses requests, calls one service and maps errors. It never runs SQL.
- `services` own `with session.begin():`, check roles, and write `audit_logs` in the same transaction. They map ORM objects to engine DTOs.
- `engines` never import `app.models`, `app.services` or `sqlalchemy`.
- `exports` take DTOs and return bytes.

**Frontend routing** (React Router 7, `createBrowserRouter`, lazy route modules). Project and equipment context lives in the URL:
`/login`, `/`, `/projects`, `/projects/new`, `/p/:projectId` (workspace), `/equipment`, `/documents`, `/p/:projectId/e/:equipmentId/{extraction|mds|review/:revisionId|vendors|vendors/:offerId|clarifications|tbe}`, `/deviations` (filterable by project), `/audit`, `/settings/{rules|schema|tbe|users|system}`.

Sidebar module links resolve against the last active equipment context, stored in localStorage. With no context, the module index shows an equipment picker. Modules that are not built yet are **hidden**, never shown as placeholder buttons. The selected review field is kept as `?field=rated_flow` so links can be shared.

---

## 2. Tooling details

**Backend `pyproject.toml` (key parts)**
- Runtime: `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2`, `psycopg[binary]>=3`, `alembic`, `pydantic>=2`, `pydantic-settings`, `python-multipart`, `pint`, `openpyxl`, `xlrd>=2`, `pdfplumber`, `pypdfium2`, `rapidocr`, `onnxruntime`, `httpx`, `reportlab`, `pyyaml`, `jinja2`, `argon2-cffi`, `typer`.
- Extras:
  - `docling = ["docling"]`, with `[tool.uv.sources] torch = { index = "pytorch-cpu" }` and an explicit `[[tool.uv.index]] name="pytorch-cpu" url="https://download.pytorch.org/whl/cpu" explicit=true`. On Linux, torch from PyPI pulls several GB of CUDA.
  - `dev = [pytest, pytest-cov, hypothesis, ruff, mypy, types-PyYAML, poethepoet, pre-commit, import-linter, xlwt]`. xlwt is only for generating `.xls` fixtures.
- `requires-python = ">=3.12,<3.13"`, built with hatchling, `packages = ["app"]`.
- ruff: `target-version="py312"`, `line-length=100`, select `E,F,W,I,B,UP,SIM,RUF,S,PT,DTZ,T20,N`. `flake8-tidy-imports.banned-api` bans:
  - `random` ("no randomness in product code")
  - `openai`, `anthropic`, `google.generativeai` ("no third-party LLM APIs")
  - `requests` ("use httpx")
  - Tests are allowed `random` only through hypothesis.
- mypy: `plugins=["pydantic.mypy"]`, `strict=true` for `app.engines.*`, `app.llm.*`, `app.jobs.*`, `disallow_untyped_defs` elsewhere.
- pytest markers: `integration`, `e2e`, `ocr`, `llm`, `docling`, `slow`.
- poe tasks: `api`, `worker`, `migrate`, `seed`, `lint`, `fmt`, `typecheck`, `test` (= `-m "not llm and not docling"`), `test-all`, `gen-demo-data`, `eval`, `export-openapi`, `docs-gen`, `check` (lint + typecheck + test).

**Frontend `package.json` scripts:** `dev`, `build` (`tsc -b && vite build`), `typecheck`, `lint` (ESLint 9 flat config with typescript-eslint type-checked rules, react-hooks, jsx-a11y), `format` (Prettier with prettier-plugin-tailwindcss), `test` (vitest run with jsdom, Testing Library and MSW), `e2e` (Playwright, Chromium only), `gen:api` (`openapi-typescript src/api/openapi.json -o src/api/schema.d.ts`). tsconfig uses `strict`, `noUncheckedIndexedAccess`, and the path alias `@/*`.

**Tailwind v4 vs v3:** use v4.
- Setup: `@tailwindcss/vite` plugin, CSS-first config (`@import "tailwindcss"; @import "tw-animate-css"; @theme inline {…}`), **no `tailwind.config.js`**, and `"tailwind.config": ""` in `components.json`. shadcn's v4 components use OKLCH variables, and `tw-animate-css` replaces `tailwindcss-animate`.
- Implication: most tutorials and agent memories assume v3 (`tailwind.config.js`, `@tailwind base`). AGENTS.md forbids reintroducing them.
- Browser floor is Chrome 111+, Safari 16.4+ and Firefox 128+, which is fine for an internal tool.

**Design tokens** (`styles/index.css`):
- Industrial blue brand scale around `#1F5A96`, slate neutrals, white surfaces.
- Status colours match the deck: compliant green-700, deviating red-700, unclear amber-700, missing slate-500. Badges always carry an icon and a text label, never colour alone.
- Fonts self-hosted through `@fontsource/ibm-plex-sans` and `@fontsource/ibm-plex-mono` (mono for values and cell references). No CDN calls. The pdf.js worker is bundled through `new URL('pdfjs-dist/build/pdf.worker.min.mjs', import.meta.url)`, with `pdfjs-dist` pinned to the version react-pdf expects.

**Job runner (`processing_jobs`)**
- Columns: `id uuid, job_type (document_extraction|vendor_offer_extraction|validation|mds_generation|compliance_run|export), payload jsonb, document_id fk null, project_id fk, status (queued|running|succeeded|failed|cancelled), priority int, attempts, max_attempts=3, run_after, locked_by, locked_at, heartbeat_at, progress 0–100, progress_message, result jsonb, error text, created_by fk users, created_at, started_at, finished_at`.
- The brief's "document extraction jobs" entity is the rows with `job_type='document_extraction'`.
- The worker (`python -m app.jobs.worker`) polls every 1 s with `FOR UPDATE SKIP LOCKED LIMIT 1` and heartbeats every 10 s. A reaper requeues `running` jobs whose heartbeat is more than 5 minutes old. Concurrency is 1 because the GPU is the bottleneck.
- Tests set `DSP_JOBS_INLINE=true`, which runs handlers synchronously in the same session.
- The frontend polls `GET /api/v1/jobs/{id}` with TanStack `refetchInterval` while the job is queued or running. No websockets.

**Configuration env vars** (`DSP_` prefix, documented in `.env.example`): `DSP_DATABASE_URL`, `DSP_TEST_DATABASE_URL`, `DSP_STORAGE_DIR`, `DSP_MAX_UPLOAD_MB=50`, `DSP_SESSION_SECRET`, `DSP_LLM_PROVIDER=ollama|openai_compat|demo|disabled`, `DSP_LLM_MODEL`, `DSP_LLM_FALLBACK_MODEL`, `DSP_OLLAMA_BASE_URL`, `DSP_LLM_NUM_CTX=8192`, `DSP_LLM_TIMEOUT_S=180`, `DSP_LLM_ALLOWED_HOSTS=localhost,127.0.0.1,host.docker.internal,ollama`, `DSP_OCR_ENGINE=rapidocr|tesseract`, `DSP_PDF_ENGINE=pdfplumber|docling`, `DSP_JOBS_INLINE=false`, `DSP_LOG_LEVEL`, `DSP_CORS_ORIGINS`.

The egress guard: `LlmProvider.__init__` raises if the base URL's host is not in the allowlist, and this is unit-tested. A rented GPU VM is reached only through an SSH tunnel to `localhost`.

---

## 3. Dev environment on this machine

**What runs where**

| Component | Dev on this laptop | Demo VM (`docker compose --profile full up`) |
|---|---|---|
| PostgreSQL 17 (`postgres:17-alpine`) | Docker; port `127.0.0.1:5432`; init script creates `datasheet_pilot_test` and `datasheet_pilot_e2e` | Docker |
| Backend API and worker | Native: `uv run poe api` / `uv run poe worker` | `backend` and `worker` services, same image |
| Frontend | Native: `npm run dev` (port 5173, proxies `/api` to `localhost:8000` so cookies are same-origin) | `web`: nginx serving `dist/` and proxying `/api`, with CSP `default-src 'self'` |
| Ollama | Native Windows app with CUDA on the RTX 3050 | Host Ollama via `host.docker.internal`, or the `ollama-docker` profile with GPU on Linux |
| OCR | RapidOCR (pip) | RapidOCR; the image can optionally add `tesseract-ocr` (build arg `WITH_TESSERACT`) |
| Docling | Optional: `uv sync --extra docling` (CPU) | Build arg `EXTRAS=docling`; models pre-downloaded at build time |

**compose.yaml sketch**

- `db`: `postgres:17-alpine`, `POSTGRES_USER=dsp`, `POSTGRES_DB=datasheet_pilot`, password from `${DSP_DB_PASSWORD:-dsp_dev_only}`, named volume `pgdata`, `./infra/postgres/init:/docker-entrypoint-initdb.d:ro`, healthcheck `pg_isready`.
- `backend` and `worker` (profile `full`): built from `infra/docker/backend.Dockerfile` with `DSP_OLLAMA_BASE_URL=http://host.docker.internal:11434`, `extra_hosts: ["host.docker.internal:host-gateway"]` (needed on Linux; harmless on Docker Desktop), and volume `storage:/data/storage`. The backend command runs `alembic upgrade head` before uvicorn.
- `web` (profile `full`): port `127.0.0.1:8080:80`.
- All ports bind to 127.0.0.1 only.

**Backend Dockerfile:** `python:3.12-slim-bookworm`; uv copied from the pinned `ghcr.io/astral-sh/uv` image; `uv sync --frozen --no-dev --extra ${EXTRAS}`; `libgl1` and `libglib2.0-0` for OpenCV (pulled in by RapidOCR); non-root user; storage at `/data/storage`; `HF_HUB_OFFLINE=1` after model pre-download.

**Local model choice (6 GB VRAM, 15.6 GB RAM)**
- Default `DSP_LLM_MODEL=qwen3:4b-instruct-2507-q4_K_M`: about 2.5 GB of weights, and an instruct (non-thinking) variant, so no think tokens interfere with JSON.
- Fallback `DSP_LLM_FALLBACK_MODEL=qwen3:1.7b`, sent with `think:false`. It is for CPU-only teammates and plumbing only, and is **never used for reported metrics**.
- W3–W4 bake-off candidates: `qwen3.5:4b` and `gemma4:e4b` (borderline on 6 GB). The harness decides, and ADR-0005 is updated with the measured numbers.
- All tags are confirmed with `ollama pull` in task S-07. They are never hardcoded.
- Request options: `temperature=0`, `num_ctx=8192`, `format=<JSON Schema>`, `think=false`.
- Windows user env for the Ollama server: `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=30m`.
- Expected throughput is a few seconds per field group, so a full PDS takes about 1–2 minutes. That is fine in a background job; the harness will measure it.

**24 GB cloud GPU route (deck budget, about 200 h):**
- Same `ollama` provider on a rented VM (for example `qwen3.6:27b` Q4 at about 17 GB, or `gemma4:26b-a4b`), reached through `ssh -L 11434:localhost:11434`. Alternatively vLLM through `openai_compat` with `response_format: json_schema`.
- Use it only for evaluation runs, and log GPU hours in `docs/project-management/compute-log.md`.
- Mentor confirmation that a team-controlled rented VM counts as "self-hosted" is OQ-013. The deck implies yes.

**Windows pitfalls and their mitigations**
- **WeasyPrint/GTK:** use ReportLab (D12).
- **torch through Docling:** optional extra, CPU index, Docling forced to `device="cpu"` so it never competes with Ollama for 6 GB of VRAM.
- **Python 3.15 on PATH:** `.python-version` contains `3.12`, and uv resolves the installed 3.12.10.
- **Line endings:** `.gitattributes` (`* text=auto eol=lf`, `*.ps1 eol=crlf`, `*.{xlsx,xls,pdf,png,jpg} binary`) and `git config core.autocrlf false`.
- **Paths:**
  - Always use `pathlib`.
  - The DB stores storage keys, never absolute paths. A key is the relative POSIX path `documents/{document_id}/v{n}/original.{ext}`.
  - UUID-based names avoid the 260-character limit and Unicode filename problems. The original filename is kept only in the `documents.original_filename` column.
- **Docker Desktop not running:** `docker compose up` fails. Start Docker Desktop and set `.wslconfig` `memory=6GB` so it does not take half the RAM. The documented fallback is the native PostgreSQL 17 installer.
- **Port 5432 in use:** override with `DSP_DB_PORT`.
- **Ollama on Linux hosts:** binds only to 127.0.0.1 by default, so set `OLLAMA_HOST=0.0.0.0` when containers need it. Docker Desktop on Windows reaches it through `host.docker.internal` without changes.
- **openpyxl:** `data_only=True` returns `None` for formulas never calculated by Excel. The generator writes literal values. The parser reads formula and cached value, and a formula without a cached value is flagged Unclear.
- **First Docling/RapidOCR run downloads models:** pre-fetch them in a `poe fetch-models` task and document the offline flags.

**First-time setup (to go in `docs/development/setup-windows.md`):** install uv (`winget install astral-sh.uv`, or `py -3.12 -m pip install uv`) → start Docker Desktop → `docker compose up -d db` → `cd backend && uv sync --extra dev` → `uv run poe migrate && uv run poe seed` → `ollama pull qwen3:4b-instruct-2507-q4_K_M` → `uv run poe api` and `uv run poe worker` (two terminals) → `cd frontend && npm ci && npm run dev`.

---

## 4. Technical risk register

| ID | Risk | L/I | Mitigation | Early trigger / owner |
|---|---|---|---|---|
| R1 | Docling weight (torch, model downloads, slow CPU runs, frequent releases) | H/M | Optional extra; pdfplumber and RapidOCR are the baseline; CPU torch index; pin an exact version; parser name recorded per job; switch only if the harness shows a gain | Install over 15 min or worse than pdfplumber on the harness: drop it / M2 |
| R2 | OCR quality on scanned PDFs | H/H | Rasterise at 300 DPI; OCR confidence feeds into field confidence; scanned results reported separately; three noise levels in the dataset; low-confidence fields forced into review | Scanned field accuracy far below text PDF: show it honestly, do not tune on test data / M2 |
| R3 | Small models give unreliable structured output (wrong values even with a valid schema) | H/H | Deterministic matcher first; small per-group schemas; values must be `null`-able with `status: not_found\|ambiguous`; grounding check; delimited input; one retry with the validation error; cloud model for evaluation | Grounding rejection rate above 20% in the bake-off / M2 |
| R4 | Outlines/Ollama compatibility (Outlines on Ollama supports JSON Schema only; Ollama grammar does not support every JSON Schema keyword) | M/M | Native Ollama `format`; schema subset rules (enums, nullable, maxLength; no `oneOf`/`pattern`); contract test that every group schema is accepted; recorded-response tests; supported Ollama range documented (tested 0.40.x) | Schema rejected by Ollama: simplify the model / M2 |
| R5 | PDF highlight lands in the wrong place (rotation, cropbox, OCR pixel mapping) | M/H | Store bounding boxes normalised to 0..1, top-left origin, after rotation/cropbox correction; fixtures with rotated and cropped pages; traceability resolver test; fall back to page-level highlight plus quote search | Traceability metric below 100% / M2 |
| R6 | `.xls` and legacy Excel (xlrd gives cached values only; merged cells) | M/L | xlrd adapter onto the same `ParsedWorkbook`; merged-cell mapping; recommend `.xlsx` in the UI | / M2 |
| R7 | Licensed standards (API 610/682, ASME B73.1) | M/H | No standard text in the repo; rules cite mentor-written summary IDs (`MRS-xxx`) or demo assumptions (`DA-xxx`); review checklist item; pre-commit check for long quoted standard passages | / continuous |
| R8 | Scope vs 4 people and 12 weeks (holidays in W3–W4) | H/H | Vertical slice first; schema frozen at M1; MoSCoW cut list (Section 7); weekly demo; `status.md` tracks the 17 steps honestly | Slice not done by end of W4: cut Docling and `.xls` / every week |
| R9 | GPU and RAM contention (Ollama, Docling, Docker, IDE on 6 GB VRAM / 15.6 GB RAM) | M/M | Docling on CPU; worker concurrency 1; WSL memory cap; `OLLAMA_MAX_LOADED_MODELS=1` | / setup |
| R10 | Team bias: the same people write the data, the gold labels and the code | H/H | Gold reviewed by mentor/engineer; one member owns gold data and does not tune the extractor; held-out variants generated with a different seed and kept out of dev fixtures | / M1 |
| R11 | Engineering rules or tolerances not supplied in time | H/M | Every judgement value is a labelled, editable demo assumption; rules carry `approval_status`; UI shows a "Demo assumption" badge | OQ unanswered for 2 weeks: escalate / weekly |
| R12 | "Time saved" metric is not credible | M/M | Written protocol, small-N study, reported as indicative with N and the conditions | / W11 |
| R13 | Version churn (Vite 8, React 19, Tailwind 4, Docling weekly releases) | M/L | Exact pins in lockfiles; upgrades only in dedicated PRs | / continuous |
| R14 | Overfitting to synthetic layouts | M/H | Generator varies label synonyms, column positions, units and sheet names; ask the mentor for at least 2 sanitised real-format PDS | / M2 |
| R15 | Performance curves and drawings | M/M | Out of automatic extraction in the POC; manual key-value entry with a page reference (`extraction_method=manual_entry`, user, reason) | / M3 |

---

## 5. Synthetic demo data

**Location:** `datasets/synthetic/v1/`, generated by `backend/devtools/demo_data/` (shares the backend venv). Every page or sheet carries a footer or cell saying "SYNTHETIC DEMO DOCUMENT – DataSheet Pilot test set – not real project data".

**Regenerate:** `cd backend && uv run poe gen-demo-data` → `python -m devtools.demo_data --out ../datasets/synthetic/v1 --seed 20261208`.

**Single source of truth:** `devtools/demo_data/scenarios/p101.yaml` holds the P-101 truth in **source units** (for example `rated_flow: {value: 528, unit: USgpm}`), the demo assumptions with their DA IDs, and each vendor's statements. Gold normalised values are **written by hand in the scenario**, not computed by product Pint code, so a conversion bug cannot cancel itself out.

**Outputs**
```
inputs/pds/          PDS_P-101.xlsx (sheet "Sheet1", rated flow at C14, labels col B, values C, units D, notes E)
                     PDS_P-101.xls (xlwt) · PDS_P-101_text.pdf (ReportLab, "Table n – …" captions, 3 pages)
                     PDS_P-101_scanned.pdf (text PDF → pypdfium2 300 DPI → seeded noise → image-only PDF)
inputs/specs/        ProjectSpec_P-101.pdf · MaterialSpec_P-101.pdf · ClientRequirements_P-101.pdf
inputs/templates/    MDS_Template_Approved_DEMO.xlsx  ({{field_key}} placeholder cells)
inputs/vendor_offers/VendorA_Offer_P-101.pdf      (worked example: 115 m3/h at rated head; "Plan 53A offered";
                                                   no casing row; hydrotest "As per standard practice"; 30 kW, IP55)
                     VendorB_Offer_P-101.xlsx     (all items addressed, flow quoted in m3/h)
                     VendorC_Offer_P-101_scanned.pdf (flow in USgpm, "Plan 53B or equivalent", IP54)
variants/            PDS_P-101_unitswap.xlsx (528 labelled m3/h; °F value in °C column; "bar" with no g/a)
                     PDS_P-101_missing.xlsx (seal plan + design temperature removed)
                     ProjectSpec_P-101_conflict.pdf (design pressure differs from PDS)
                     PDS_P-101_multivalue.pdf (same label "Rated flow" twice with different values)
                     VendorD_Offer_ambiguous.pdf ("seal plan to suit", "cast steel" without grade)
heldout/             same structure, seed 99991, NOT used in dev fixtures (R10)
gold/extraction/<input>.gold.json   per-field original value/unit, locator, normalised value/unit (pre-engineer)
gold/mds_P-101.approved.gold.json   approved requirements (120 m3/h, Plan 53B, casing DA-001, 1.5 × MAWP, 30 kW IP55)
gold/compliance/vendor_{A,B,C,D}.gold.yaml  field → class + expected clarification intent
manifest.yaml        case id, input_type (excel|text_pdf|scanned_pdf), files, gold refs, seeded_errors[{type, field, docs}]
README.md            what each file tests; label provenance (team-made, pending mentor review)
```

**Notes**
- **Extraction gold vs approved gold.** 528 USgpm converts to 119.92 m3/h, but the approved MDS says 120 m3/h. Two gold files keep "extraction accuracy before engineer edits" and "approved baseline" separate. The e2e test performs an explicit, audited engineer correction to 120 m3/h unless the mentor approves a rounding policy that already gives 120 (OQ-002). The flow check then gives (120 − 115)/120 = 4.17%, matching the deck.
- **Determinism:**
  - ReportLab uses `invariant=1`.
  - openpyxl document properties get fixed created/modified dates, and `determinism.normalize_zip()` rewrites zip entry timestamps to 1980-01-01.
  - Scan noise comes from `numpy.random.default_rng(seed)`: 0.6° rotation, Gaussian σ=6, slight blur, JPEG q=70. Light, medium and heavy levels are produced.
  - CI regenerates into a temp dir and compares a content digest (cell values and page text/raster hashes). Bytes must also match except where documented.
- **Seed DB:** `uv run poe seed` loads users (`engineer@demo`, `approver@demo` with a dev-only password from env), the field schema, rules, TBE defaults and the built-in template. It never inserts extraction or compliance results. `seed --with-demo-project` creates P-101 and uploads the files **through the service layer**, so real jobs run.

---

## 6. Testing and evaluation

**Test DB strategy:** the compose Postgres with its own database `datasheet_pilot_test`.
- Session fixture: `alembic upgrade head` once.
- Per-test: connection-level transaction with `join_transaction_mode="create_savepoint"`, rolled back at the end.
- `DSP_JOBS_INLINE=true`; a `FrozenClock` is injected.
- CI uses a GitHub Actions `services: postgres:17`.
- Testcontainers is rejected because it adds a Docker-from-Python dependency with no benefit over compose.

**Layout and the 11 test categories**

| # | Category | Test modules |
|---|---|---|
| 1 | MDS field extraction accuracy | `unit/extraction/test_label_matcher.py`, `test_value_parser.py`, `test_grounding.py`, `test_llm_extractor_contract.py` (fake provider); `integration/test_extraction_{excel,text_pdf,scanned}.py`; accuracy itself measured by the harness (regression floor only for the demo extractor) |
| 2 | Unit conversion correctness | `unit/units/test_conversions.py` (hand-computed table: m3/h↔USgpm, barg↔psig, degC↔degF, kW↔hp, mm↔in, cP/cSt), `test_pressure_basis.py` (g/a never mixed; bare "bar" not converted), `test_incompatible_dimensions.py`, `test_precision.py`, `test_roundtrip_property.py` (hypothesis) |
| 3 | Missing and conflict detection | `unit/validation/test_missing.py`, `test_multi_value.py`, `test_conflicts.py` (cross-document), `test_unit_checks.py`, `test_low_confidence.py`; `integration/test_seeded_variants.py` |
| 4 | Numeric compliance | `unit/compliance/test_numeric_checks.py` (120 vs 115 → DEVIATING, "4.17% below"; exact match; tolerances from config; unit mismatch → converted or UNCLEAR) |
| 5 | Text clause classification | `unit/compliance/test_text_clause_contract.py` (fake LLM: unverifiable quote → UNCLEAR; no evidence → MISSING), `test_text_clause_demo.py`, `test_arbitration.py` (LLM never overrides a numeric result); `llm/test_text_clause_ollama.py` |
| 6 | Source traceability | `unit/ingestion/test_locators.py`, `test_pdf_bbox_normalisation.py` (rotated/cropped fixtures), `test_xlsx_coordinates.py`; `integration/test_traceability_api.py` (every populated field's reference resolves) |
| 7 | MDS versioning | `unit/mds/test_versioning.py` (diff, content hash); `integration/test_mds_revisions.py` (Draft 1 → Draft 2 → Revision 1; field change rows hold previous value, new value, user, time, reason) |
| 8 | Engineer approval | `integration/test_approval.py` (approver role only; blocked by unresolved conflicts per config; transaction; approved revision immutable through a DB trigger; vendor upload blocked before approval) |
| 9 | Deviation and clarification generation | `unit/clarifications/test_generator.py` (the 5 worked-example questions); `integration/test_deviation_register.py` (every Deviating item gets a record) |
| 10 | TBE scoring | `unit/tbe/test_scoring.py` (weights must total 100; explanation contents; links to compliance rows; no score without data), `integration/test_tbe_overrides.py` |
| 11 | Audit logging | `integration/test_audit_coverage.py`: parametrised over every mutating route from `app.routes`, asserting an audit row with actor, action, entity, before/after; `test_audit_append_only.py` (UPDATE/DELETE rejected by trigger) |
| – | Platform | `integration/test_uploads.py` (magic bytes, size limit, xlsx zip-bomb cap, no public path), `test_auth.py`, `test_jobs_worker.py`, `test_migrations.py` (upgrade, downgrade, `alembic check`), `unit/llm/test_egress_guard.py` |
| – | Worked example | `e2e/test_worked_example_p101.py`: upload PDS.xlsx → extract → Draft 1 → engineer correction → approve Revision 1 → Vendor A → compliance gives exactly 2 Deviating, 1 Missing, 1 Unclear, 1 Compliant with evidence → clarifications → 2 deviation records → TBE computed → MDS/TBE exports open (openpyxl/pypdfium2). Runs with `demo` provider in CI and `ollama` under the `llm` marker |

**Evaluation harness** (`uv run poe eval -- --dataset ../datasets/synthetic/v1 --split dev|heldout --provider ollama --model …`)
- Runs the engines directly (the same code services call) for each manifest case, then writes `reports/evaluation/<YYYYMMDD-HHMM>_<gitsha>/{metrics.json, report.md, confusion_matrix.csv, per_field.csv}`.
- `report.md` records model, provider, prompt versions, config hash, dataset version and the parser and OCR engines used.
- Metrics, each reported per input type (Excel / text PDF / scanned PDF):
  1. **Field accuracy** = populated fields matching extraction gold ÷ populated fields. Numbers match if equal after rounding to the gold's stated precision; text matches after casefold, whitespace and punctuation normalisation plus an alias table. Coverage (populated ÷ gold) is reported next to it.
  2. **Unit error rate** = numeric fields with a wrong original unit, wrong normalised unit, or wrong conversion ÷ populated numeric fields.
  3. **Missing/conflict recall** = seeded issues flagged ÷ seeded issues. Precision is also reported.
  4. **Compliance classification:** accuracy and macro-F1 over the 4 classes against `gold/compliance`, computed by our own tested functions with no sklearn dependency.
  5. **Traceability coverage** = populated fields whose reference resolves through `locators.resolve()` and whose resolved text contains the original value ÷ populated fields.
  6. **Time saved:** loaded from `reports/time_study/*.csv`, recorded under `docs/evaluation/time-study-protocol.md`; reports medians and N.
- The report prints a "Target (proposed, to be agreed with mentor) vs Measured" table. Report files are never hand-edited.
- It also produces a confidence calibration table (confidence bucket vs accuracy) to validate the heuristic in `config/extraction/confidence.yaml`.

**Frontend tests**
- Vitest, Testing Library and MSW for:
  - `ConfidenceMeter` thresholds
  - `ComplianceBadge` text plus icon
  - `ReasonDialog` (cannot submit without a reason)
  - Review `FieldRow` edit, mark-verified and not-applicable flows
  - `WorkflowStepper` states
  - The approval dialog showing blocking issues
- Playwright `e2e/happy-path.spec.ts` (Chromium):
  - `webServer` starts the API on :8001 against `datasheet_pilot_e2e` with `DSP_LLM_PROVIDER=demo` and `DSP_JOBS_INLINE=true`, plus Vite.
  - Flow: login → create project and P-101 → upload the synthetic PDS → extract → open review → click a source chip (asserts sheet highlight on C14) → correct flow with a reason → approve → upload Vendor A → assert the 5 classifications and the "Demo extractor" label → deviation register → TBE → download both exports.
  - Runs nightly or manually in CI, and before every milestone.

**CI (`.github/workflows/ci.yml`)**
- Backend: ruff, mypy, import-linter, `alembic check`, pytest with coverage. Coverage is reported from M1; `--cov-fail-under=85` applies to `app/engines` from M2.
- Frontend: lint, typecheck, vitest, build.
- Drift checks: `poe export-openapi && npm run gen:api && git diff --exit-code`; demo data regeneration digest; `docs-gen` output unchanged.
- Honest-data guard: fail if `git grep -nE "faker|mockData|Math\.random|placeholder=\"TODO" frontend/src` finds anything. MSW lives only in `*.test.tsx` and `src/test/`.

---

## 7. Roadmap

Calendar is indicative, with W1 starting 2026-12-07; shift it to match the academic calendar. W3–W4 include the year-end holidays, so plan at about 60% capacity.

**Owners**
- **M1 Platform:** DB, auth, audit, jobs, approvals and versioning, CI, Docker.
- **M2 Ingestion & AI:** parsers, OCR, LLM provider, extraction, grounding, bake-off, harness.
- **M3 Engineering logic:** schema, units, rules, MDS builder and exports, compliance, TBE, dataset and gold with the mentor.
- **M4 Frontend & UX:** design system, all screens, Playwright.
- Everyone documents their own area.

| Phase / weeks | Deliverables | Definition of done |
|---|---|---|
| 1 Data & schema, W1–2 (ends 2026-12-18) **M1 schema frozen** | Repo, tooling, CI, compose; baseline migration; auth; projects, equipment, documents and upload; field schema v1.0 (11 groups); units module; dataset v1 generator with gold; docs skeleton; AGENTS.md; ADR-0001…0008; Ollama model spike | `centrifugal_pump.v1.yaml` has `status: frozen` and git tag `schema-v1.0`; mentor sign-off recorded in the OQ log; `docs/domain/field-schema.md` generated; units tests green; generator deterministic in CI; M1 report filed |
| 2 Parsing & extraction, W3–4 | xlsx, xls, text-PDF and OCR parsers; locators; label matcher; LLM group extraction with grounding; demo extractor; validation flags; job worker; Extraction UI with source chips and SheetViewer; harness v0 | Integration tests green for 3 input types; first harness report committed (any numbers, honestly reported); **vertical slice S-01…S-32 complete** |
| 3 Rules & draft MDS, W5–6 (ends 2027-01-15) **M2 first draft MDS** | Rules engine with YAML rules (approval_status shown); MDS builder (built-in demo template and uploaded `{{field}}` template); Draft revisions; validation report; MDS Excel and PDF export; MDS Generation UI | A draft MDS is produced from each input type through the UI; exports open; demo template banner visible; M2 report with harness numbers |
| 4 Engineer review UI, W7–8 | Split review screen (PdfViewer and SheetViewer with highlight; field panel); correct, change unit, verify, N/A with reason, resolve conflict, comments, accept/reject; versioning; approval transaction and immutability trigger; Audit History UI | Playwright: correct, resolve conflict and approve gives "Revision 1 (Engineer Approved)"; audit coverage test green |
| 5 Vendor compliance, W9–10 (ends 2027-02-12) **M3 approved MDS + compliance matrix** | Gating on approved MDS; vendor offer upload and extraction; numeric checks; text-clause LLM and demo checks; arbitration; compliance matrix (side-by-side vendors, filters, evidence, override with reason); clarification drafts (edit, approve, export) | Worked example reproduced by real logic for Vendor A (e2e test); B, C and D processed; M3 report |
| 6 TBE & evaluation, W11–12 (ends 2027-02-26) **M4 TBE demo + evaluation report** | Deviation register; TBE configuration (weights validated to 100%), scoring with explanations, overrides; TBE PDF and Excel; dashboard from real data; full harness on dev and held-out splits; time study; demo script; hardening | All 17 success steps "implemented and tested" in `status.md` with test links; evaluation report committed; demo rehearsed on the `full` compose profile |

**Cut list if behind schedule.** These must stay: steps 1–17 on Excel and text-PDF PDS, Ollama and demo providers. Cut in this order: Docling, `.xls`, scanned vendor offers, uploaded-template fill (keep the built-in demo template), Recharts visuals, audit hash chain. Won't do: other equipment types, commercial evaluation, SSO, multi-tenancy.

**First vertical slice: ordered tasks** (Phase 1 foundation plus Excel PDS → extraction → draft MDS; target end of W4)

| # | Task | Owner | Depends on | Done when |
|---|---|---|---|---|
| S-01 | `git init -b main`; `.gitattributes`, `.gitignore` (storage/, .venv/, node_modules/, reports/evaluation/_scratch/, .env), `.editorconfig`; **move** `09368.pptx.pdf` → `docs/archive/proposal/09368.pptx.pdf`; archive the brief as `docs/archive/build-brief-2026-12-08.md`; `AGENTS.md` and `CLAUDE.md`; docs skeleton with READMEs | M1 | – | Tree matches Section 8; the PDF exists only in the archive |
| S-02 | Install uv; `backend/pyproject.toml` (deps, extras, ruff, mypy, pytest, poe); `app/main.py` with `/api/v1/health`; `core/config.py` | M1 | S-01 | `uv run poe check` green on an empty test suite |
| S-03 | `compose.yaml` (db), `infra/postgres/init/01-create-test-dbs.sql`, `.env.example` | M1 | S-01 | `docker compose up -d db` healthy; both DBs exist |
| S-04 | `core/db.py`, Alembic with naming conventions; `0001_baseline`: users, user_sessions, projects, equipment, documents, processing_jobs, audit_logs (append-only trigger) | M1 | S-02, S-03 | `test_migrations.py` green |
| S-05 | `request_context`, `audit_service.record()`, test fixture harness (savepoint, inline jobs, frozen clock) | M1 | S-04 | Audit unit test green |
| S-06 | Auth: login, logout, me; argon2; session cookie; role dependencies; `cli create-user`, `seed` users | M1 | S-05 | `test_auth.py` green |
| S-07 | Ollama spike: pull default and fallback models; script sends one group schema with `format`; record latency and VRAM in `docs/development/ollama-and-models.md` | M2 | – | Notes committed with measured values |
| S-08 | Field schema v1 YAML (11 groups, fields from the brief, synonyms, units, `required` marked DA where judgement is needed) and `engines/extraction/schema.py` | M3 | S-02 | Schema loads; per-group Pydantic models built; `docs-gen` writes `field-schema.md` |
| S-09 | `engines/units`: registry (USgpm, barg/bara, psig/psia, m of liquid), aliases, `convert()` returning `ConversionRecord` (method, factor, Pint version), precision policy, basis rules | M3 | S-02 | Category 2 tests green |
| S-10 | Projects and equipment services and API (category enum = `centrifugal_pump` only; tag unique per project) with audit | M1 | S-06 | Integration tests green |
| S-11 | `core/storage.py` and document upload, list, download (streamed, authenticated), soft-delete and replace with reason; magic-byte, size and zip-bomb validation; sha256 | M1 | S-10 | `test_uploads.py` green |
| S-12 | Demo data generator v0: scenario YAML, `PDS_P-101.xlsx`, extraction gold JSON, manifest, determinism helper | M3 | S-08 | `poe gen-demo-data` gives a stable digest twice |
| S-13 | `engines/ingestion/xlsx.py` → `ParsedWorkbook` (sheets, cells A1 refs, merged ranges, number formats, formula and cached value) and `locators.py` | M2 | S-02 | Coordinate tests green |
| S-14 | Sheet grid API `GET /documents/{id}/sheets`, `/sheets/{name}/cells?range=` (cached parse in `derived/`) | M2 | S-11, S-13 | API test green |
| S-15 | `value_parser.py` (number with unit in the same cell or an adjacent units column/header) and `label_matcher.py` (synonyms, fuzzy ratio with recorded score) | M2 | S-09, S-13 | Extracts all P-101 Excel gold fields with `Sheet1!C14`-style references |
| S-16 | Migration 0002: extracted_fields, source_references, llm_invocations, engineering_rules, validation_results | M1 | S-04 | `alembic check` clean |
| S-17 | `jobs/queue.py`, `worker.py`, `handlers.py`; jobs API; extraction service (parse → match → normalise → persist with status `pending_review`) | M1+M2 | S-15, S-16 | `test_jobs_worker.py` green; uploading a PDS creates a job that succeeds |
| S-18 | `confidence.py` (heuristic v1 from `confidence.yaml`, no randomness) and `validation/` (missing, multi-value, cross-document conflict, invalid unit, low confidence) | M2 | S-17 | Category 3 unit tests green |
| S-19 | `llm/provider.py` (protocol, egress guard), `ollama.py`, `demo.py`; `llm_extractor.py` (locator-annotated input, group schema, grounding, one retry); used only for fields the matcher did not resolve | M2 | S-07, S-17 | Contract tests green; `llm`-marked test passes locally on the GPU |
| S-20 | `GET /system/status` (provider, model reachable, OCR engine, Docling available) | M2 | S-19 | Shown in Settings → System |
| S-21 | Rules engine v0 and `rules.yaml` (required populated, positive rated flow, design ≥ operating pressure where configured; all `approval_status: demo_assumption`) | M3 | S-18 | Rule unit tests green; validation_results persisted |
| S-22 | Migration 0003: mds_templates, mds_documents, mds_revisions, mds_field_values, mds_field_changes; built-in demo template; `mds/builder.py` (populated or explicitly "Not available", original and normalised values, reference, confidence, conflicts) | M3 | S-21 | Draft 1 created from P-101 Excel |
| S-23 | Validation report (JSON → API) and `exports/mds_xlsx.py` with "DEMONSTRATION TEMPLATE" and "DRAFT – NOT APPROVED" marks | M3 | S-22 | File opens and contains a reference for every populated field |
| S-24 | Frontend scaffold: Vite, React 19, TypeScript, Tailwind v4, `shadcn init`, fonts, tokens, AppShell with only implemented nav items, login page | M4 | S-06 | `npm run build`, lint and typecheck green |
| S-25 | `poe export-openapi` → `gen:api`; `client.ts`; query-key conventions; error toast mapping (problem+json) | M4 | S-24 | Typed calls compile |
| S-26 | Projects list/create; project workspace with `WorkflowStepper` fed by `GET …/workflow` (`engines/workflow.py`) | M4+M1 | S-25 | Stage states come from the DB |
| S-27 | Equipment tags and Document Library (drag-drop upload, type badge, replace/delete with `ReasonDialog`) | M4 | S-26, S-11 | Vitest green |
| S-28 | PDS Extraction page: start job, `JobProgress`, field table grouped by 11 groups (original, normalised, unit, confidence, `SourceRefChip`, flags), `DemoLabel` when the provider is demo | M4 | S-27, S-18 | Shows real job output |
| S-29 | `SheetViewer` (virtualised grid, sheet tabs, scroll-to and highlight cell) opened from `SourceRefChip` | M4 | S-14, S-28 | Clicking the chip highlights C14 |
| S-30 | MDS Generation page: generate Draft, field list with "Not available" markers, validation report panel, Excel download | M4 | S-23 | Downloads the real export |
| S-31 | Dashboard v0 (`/dashboard/summary` SQL counts, recent activity from audit_logs) | M1+M4 | S-26 | No literal numbers in the component |
| S-32 | `e2e/test_slice_excel.py`, Playwright slice smoke test, harness v0 (Excel: accuracy, unit errors, traceability, recall), slice report in `docs/project-management/status/` | All | S-01…S-31 | CI green; harness report committed; status.md updated for steps 1–7 |

---

## 8. Documentation (`docs/`, internal)

`docs/README.md` starts with "Internal – do not distribute" and gives a new member a reading order: overview → workflow → glossary → architecture → setup.

```
docs/
├─ README.md                         index + reading order + doc ownership table
├─ archive/                          FROZEN sources (never edited; corrections go in decision-log)
│  ├─ README.md                      provenance, dates, how to cite
│  ├─ proposal/09368.pptx.pdf        Techgium deck (moved from repo root)
│  └─ build-brief-2026-12-08.md      the original build brief, verbatim
├─ product/
│  ├─ overview.md                    problem, users, value, scope, non-goals (not a chatbot/converter/CRUD)
│  ├─ requirements.md                REQ-M{1..5}-nnn numbered from the brief; each lists verifying tests
│  ├─ success-criteria.md            the 17 steps → acceptance test IDs
│  ├─ workflow-and-gating.md         stage state machine, approval gates, what blocks what
│  ├─ worked-example-p101.md         the deck's 5-row example, expected results, demo assumptions used
│  └─ ui-guidelines.md               tokens, status semantics, nav (13), table patterns, anti-patterns list
├─ domain/
│  ├─ glossary.md                    see seed list below
│  ├─ centrifugal-pump-primer.md     plain-language meaning of each schema field (no standard text)
│  ├─ field-schema.md                GENERATED from YAML (do not edit by hand)
│  ├─ units-and-conversions.md       gauge/absolute policy, ambiguous units, precision/rounding, conversion records
│  ├─ standards-policy.md            how API 610/682 & ASME B73.1 may be used; MRS-xxx summary format; licensing
│  ├─ demo-assumptions.md            DA register: id, value, where used, why, status (open/approved/replaced)
│  └─ rules-catalogue.md             GENERATED from rules YAML: id, logic, severity, approval_status, source
├─ architecture/
│  ├─ overview.md                    C4 context/container (Mermaid), modular monolith, process model (api/worker)
│  ├─ backend-layers.md              api/services/engines contract, transactions, error model
│  ├─ data-model.md                  ER diagram (Mermaid) + table-by-table notes, triggers, immutability
│  ├─ ingestion.md                   parsers, ParsedDocument model, OCR, Docling option, file validation
│  ├─ source-references.md           locator grammar, bbox normalisation, resolver, viewer highlighting
│  ├─ extraction-and-llm.md          matcher → LLM → grounding; provider abstraction; prompts; egress guard; models
│  ├─ confidence-and-validation.md   confidence heuristic v1, flags, conflict handling (never auto-resolved)
│  ├─ rules-engine.md                rule schema, check registry, severities, versioning of rules
│  ├─ mds-generation-and-versioning.md templates, builder, revisions, approval transaction, content hash
│  ├─ compliance-engine.md           check methods, tolerances, arbitration, evidence, overrides
│  ├─ clarifications-deviations-tbe.md templates, register lifecycle, scoring formulas + explanations
│  ├─ jobs.md                        processing_jobs, worker, retries, reaper
│  ├─ frontend.md                    routes, feature folders, query conventions, review screen anatomy
│  ├─ security-and-audit.md          auth, roles, uploads, storage, audit_logs, threat list
│  └─ exports.md                     Excel/PDF layouts, watermarks, generated_exports
├─ adr/  0000-template.md
│        0001-modular-monolith-monorepo.md  0002-uv-python-312.md  0003-postgres-job-queue.md
│        0004-ollama-native-structured-outputs.md  0005-default-local-model.md
│        0006-deterministic-first-extraction-and-grounding.md  0007-reportlab-pdf-export.md
│        0008-tailwind-v4-shadcn.md  0009-postgres-only-tests.md  0010-rapidocr-default-ocr.md
│        0011-session-cookie-auth.md  0012-docling-optional.md  0013-numeric-check-precedence.md
│        0014-confidence-heuristic-v1.md
├─ development/
│  ├─ setup-windows.md  running-locally.md  docker.md  ollama-and-models.md  testing.md
│  ├─ demo-data.md  coding-conventions.md  git-workflow.md  troubleshooting.md
│  └─ how-to/ add-schema-field.md  add-rule.md  add-check-method.md  add-unit-alias.md
│             add-api-endpoint.md  add-frontend-page.md  add-migration.md  change-prompt-or-model.md
├─ evaluation/
│  ├─ metrics-definitions.md         exact formulas, matching rules, per-input-type reporting
│  ├─ time-study-protocol.md         tasks, participants, timing sheet, threats to validity
│  └─ results-index.md               links to committed harness reports only
└─ project-management/
   ├─ roadmap.md  milestones.md  team-and-ownership.md  risk-register.md
   ├─ open-questions-for-mentor.md   OQ log (id, question, why it matters, demo assumption, status, answer, date)
   ├─ decision-log.md                small decisions not worth an ADR; brief/deck deviations
   ├─ status.md                      the 17 steps × {not started | implemented-untested | implemented-tested | demo-verified} + evidence links
   ├─ compute-log.md                 GPU hours used vs budget
   └─ status/milestone-reports/M1.md … M4.md   (template below)
```

**Glossary seed (`domain/glossary.md`).** Each entry is 1–3 plain sentences written by the team:
- Documents and process: PDS, MDS, TBE, enquiry/RFQ, vendor offer, deviation, clarification, deviation register.
- Hydraulics and pressure: rated vs normal flow, differential head, suction/discharge pressure, NPSHa/NPSHr, BEP, shut-off head, MAWP, design pressure/temperature, hydrotest, gauge vs absolute pressure (barg/bara, psig/psia), SG, viscosity (cP vs cSt).
- Mechanical: API 682 seal arrangement and piping plan (for example "Plan 53A/53B" as identifiers only), IP rating (IEC 60529 code), casing material and grade.
- System terms: provenance, source reference/locator, confidence, grounding, normalised value, conversion record, gold set, macro-F1, demo assumption (DA), mentor rule summary (MRS).

**Milestone report template (`status/milestone-reports/Mx.md`):** Implemented (with REQ IDs) · Files changed (git diff stat range) · Tests run and results (command, pass/fail counts, CI link) · Evaluation numbers (link to the committed harness report, or "not measured") · Incomplete or partial features · Known defects · How to run and verify (exact commands and demo steps) · Open questions raised or answered · Next milestone plan.

---

## 9. AGENTS.md (full draft)

Also create `CLAUDE.md` at the repo root containing exactly `@AGENTS.md`.

````markdown
# AGENTS.md — Operating manual for AI coding agents

This file governs every AI coding agent working in this repository (Claude Code reads it via `CLAUDE.md`).
Direct instructions from a human team member take precedence; record any resulting deviation from this
file in `docs/project-management/decision-log.md`.

## 1. What this product is
DataSheet Pilot is an AI-assisted engineering document processing and Technical Bid Evaluation (TBE)
platform for **centrifugal pumps only**. It turns a Process Data Sheet (PDS) into a Mechanical Data Sheet
(MDS), checks vendor offers against the engineer-approved MDS, and produces a compliance matrix,
clarification questions, a deviation register and a configurable TBE.
It is an academic proof of concept (Techgium; 4 people, 12 weeks). It is NOT a chatbot, a PDF converter
or a CRUD dashboard. Engineering accuracy, traceability and human accountability outrank features.

## 2. Sources of truth (read before non-trivial work)
1. `docs/archive/build-brief-2026-12-08.md` — functional spec (frozen).
2. `docs/archive/proposal/09368.pptx.pdf` — team proposal deck (frozen).
3. `docs/product/requirements.md`, `docs/adr/`, `docs/domain/demo-assumptions.md`,
   `docs/project-management/open-questions-for-mentor.md`, `docs/project-management/status.md`.
4. Code and `backend/config/`.
If the brief and the deck disagree: the brief governs build detail, the deck governs scope. Log it in
`decision-log.md` and, if engineering judgement is involved, open an OQ entry.

## 3. Non-negotiable principles
P1  Provenance. Every extracted or populated value carries a source reference (document, sheet/cell or
    page/table/row/bbox, verbatim quoted text). A value without a source is either `missing`,
    `not_applicable` (with reason) or a `manual_entry` (with user and reason). No exceptions.
P2  Deterministic numbers. Unit conversion, comparison, tolerance checks, rounding and scoring happen in
    Python (Pint / Decimal) in `app/engines/`. The LLM never calculates, converts, compares, scores,
    approves or chooses between conflicting values. LLM output is limited to verbatim text spans,
    locators and a classification of free-text clauses.
P3  Unclear over guessing. Ambiguous unit, basis, wording or evidence → `unclear`. No evidence →
    `missing`. Never fill a gap with a plausible value.
P4  No silent conflict resolution. Multiple or conflicting values are all stored and shown with sources;
    only an engineer resolves them, with a reason.
P5  Originals are immutable. Never overwrite uploaded files, `original_value`, `original_unit` or source
    references. Normalised values are stored separately with a conversion record. Never convert when the
    unit or pressure basis (gauge/absolute) is ambiguous; never mix incompatible dimensions.
P6  Human approval. Only a user with the approver role can approve an MDS revision, by explicit action,
    inside a DB transaction. Approved revisions are immutable. Vendor compliance is impossible without an
    approved revision. Nothing is "released" automatically. AI never approves anything.
P7  Audit everything. Every state-changing service function writes `audit_logs` in the same transaction
    (actor, action, entity, before/after, reason, timestamp). Overrides require a reason and record the
    responsible engineer.
P8  Local AI only. LLM calls go only to self-hosted endpoints via `app/llm/` (egress allowlist
    `DSP_LLM_ALLOWED_HOSTS`). Never add SDKs or calls for third-party LLM APIs. No telemetry, no CDNs.
P9  No invented engineering. Do not invent requirements, thresholds, tolerances, material grades or
    scoring formulas. Anything needing judgement is a labelled, editable demo assumption (`DA-nnn` in
    `docs/domain/demo-assumptions.md`) and/or an open question (`OQ-nnn`). Rules carry
    `approval_status: demo_assumption | mentor_approved`.
P10 Standards licensing. Never reproduce text from API 610, API 682, ASME B73.1 or any licensed
    standard. Rules may reference mentor-approved summaries (`MRS-nnn`) only.
P11 Honest product. No mock/fake data, hardcoded statistics, random numbers, fake charts, placeholder
    buttons or hardcoded compliance results in product code. Unbuilt features are hidden, not faked.
    The demo extractor/classifier is always labelled "Demo extractor — not AI" in data
    (`extraction_method`) and UI.
P12 Honest reporting. Never claim a feature works unless it is implemented AND tested; never quote a
    metric that is not in a committed harness report under `reports/evaluation/`. POC targets are
    targets, not results.

## 4. Repository map
- `backend/app/api/v1/`      FastAPI routers (HTTP only)
- `backend/app/services/`    use cases: transactions, authorisation, audit, job enqueue
- `backend/app/engines/`     PURE logic: ingestion, extraction, validation, units, rules, mds,
                             compliance, clarifications, tbe, workflow (no DB/HTTP imports)
- `backend/app/llm/`         provider protocol, ollama / openai_compat / demo providers, prompts/*.j2
- `backend/app/exports/`     Excel (openpyxl) and PDF (ReportLab) writers
- `backend/app/jobs/`        Postgres job queue + worker (`python -m app.jobs.worker`)
- `backend/app/models/`      SQLAlchemy ORM;  `backend/app/schemas/` Pydantic API DTOs
- `backend/config/`          field schema, unit aliases/precision, confidence, rules, check methods,
                             clarification templates, TBE defaults, built-in demo MDS template
- `backend/alembic/`         migrations;  `backend/tests/` unit | integration | e2e | llm
- `backend/devtools/`        demo_data generator, evaluation harness, docs generators (not shipped)
- `frontend/src/`            app/ (router, shell), api/ (generated types + client), components/ui (shadcn),
                             components/common, features/<module>/, styles/
- `datasets/synthetic/v1/`   GENERATED test/demo documents + gold data (regenerate, never hand-edit)
- `reports/evaluation/`      harness outputs (never hand-edit)
- `docs/`                    internal documentation; `docs/archive/` is frozen
- `infra/`, `compose.yaml`   Docker (Postgres always; full stack via `--profile full`)

## 5. Environment and commands (Windows 11, Git Bash; also work on Linux/macOS)
Prereqs: uv, Node ≥ 22 (npm; no pnpm), Docker Desktop running, Ollama (native).
```bash
docker compose up -d db                        # Postgres 17 on 127.0.0.1:5432
cd backend
uv sync --extra dev                            # add --extra docling only if you need Docling
uv run poe migrate                             # alembic upgrade head
uv run poe seed                                # users, schema, rules, templates (no fake results)
uv run poe api                                 # http://localhost:8000/docs
uv run poe worker                              # job worker (second terminal)
uv run poe check                               # lint + typecheck + tests (must pass before you finish)
uv run poe test-all                            # includes llm/docling-marked tests (needs Ollama/extras)
uv run poe gen-demo-data                       # regenerate datasets/synthetic/v1
uv run poe eval -- --provider demo             # evaluation harness → reports/evaluation/_scratch
uv run poe export-openapi                      # then: cd ../frontend && npm run gen:api
cd ../frontend
npm ci && npm run dev                          # http://localhost:5173 (proxies /api)
npm run lint && npm run typecheck && npm test
npm run e2e                                    # Playwright happy path (starts its own servers)
ollama pull qwen3:4b-instruct-2507-q4_K_M      # default model; see docs/development/ollama-and-models.md
```
Use relative or forward-slash paths; never write absolute Windows paths into code, config or the DB.

## 6. Architecture rules
- api → services → engines. Engines never import `sqlalchemy`, `app.models` or `app.services`.
- Services own transactions (`with session.begin():`) and write the audit row in the same transaction.
- Long work (parsing, OCR, LLM, compliance runs, exports) runs as a `processing_jobs` job, never inside a
  request and never via FastAPI BackgroundTasks.
- Engines receive the LLM provider by injection; tests use the fake provider.
- Domain configuration lives in `backend/config/*.yaml`, is validated by Pydantic on load, is
  versioned, and is seeded into the DB; runtime edits go through services (audited).
- Deterministic checks take precedence: an LLM result may never replace or silently disagree with a
  numeric check; disagreements are stored and flagged for review.
- Uploaded files live under `DSP_STORAGE_DIR` and are served only through authenticated streaming
  endpoints. Never place them under `frontend/public` or expose static URLs.

## 7. Conventions
Python: 3.12, typed, ruff-formatted (100 cols), mypy strict in engines/llm/jobs. Timezone-aware UTC
datetimes only. UUID primary keys. Engineering numbers as `Decimal`/`NUMERIC`, plus the verbatim
original text. No `print`, no `random`, no `requests` (use httpx). Errors as RFC 9457 problem+json.
DB: snake_case plural tables, `created_at/updated_at timestamptz`, FKs everywhere, every schema change
via Alembic (`alembic revision --autogenerate`, then review by hand). Approved revisions and audit
logs are protected by DB triggers — do not weaken them.
API: `/api/v1/...`, request models `extra="forbid"`, enums as string literals (they flow to TS).
Frontend: TypeScript strict; data via TanStack Query hooks in `features/<x>/api.ts`; types only from
`src/api/schema.d.ts` (generated — never edit); shadcn components added via CLI; Tailwind v4 CSS-first
config (`@theme` in `styles/index.css`) — never add `tailwind.config.js` or v3 directives. Status shown
with icon + text, never colour alone. No component over ~300 lines; split into feature components.
Units: use `engines/units` only; every normalisation returns a `ConversionRecord`; precision comes from
`config/units/precision.yaml`.
Naming: `field_key` snake_case (e.g. `rated_flow`); rule IDs `R-<AREA>-nnn`; demo assumptions `DA-nnn`;
open questions `OQ-nnn`; requirements `REQ-M<module>-nnn`.

## 8. Recipes
### 8.1 Add or change a schema field
1. Edit `backend/config/field_schema/centrifugal_pump.v1.yaml` (group, `key`, `display_name`,
   `value_type`, `dimension`, `canonical_unit`, `accepted_units`, `labels` synonyms, `required`,
   `compliance_check`, `llm_hint`). After M1 the schema is frozen: changes need a minor version bump and
   a decision-log entry.
2. If `required` or any default reflects engineering judgement, add/update a `DA-nnn` entry.
3. Add the field to the generator scenario and gold files; regenerate data.
4. Tests: loader test, matcher test with at least two label synonyms, a units test if a new dimension.
5. `uv run poe docs-gen` (updates `docs/domain/field-schema.md`); `poe export-openapi` + `npm run gen:api`
   if enums changed.
### 8.2 Add or change an engineering rule
1. Add to `backend/config/rules/centrifugal_pump.rules.yaml`: `id`, `name`, `description`, `check`
   (registered check type), `params`, `applies_to`, `severity` (info|warning|error|blocking),
   `approval_status`, `source_reference` (`MRS-nnn` or `DA-nnn`), `enabled`.
2. Never encode a threshold you were not given; use `approval_status: demo_assumption` and log a DA/OQ.
3. Unit tests: pass, fail, missing input, unit mismatch. Results must include expected, actual and a
   human-readable explanation.
4. `poe docs-gen` (updates `rules-catalogue.md`).
### 8.3 Add a compliance check method
1. Create `backend/app/engines/compliance/checks/<name>.py`; register with `@register_check("<name>")`;
   define a Pydantic params model; return `CheckResult(classification, expected, actual, explanation,
   evidence_refs, method, method_version)`.
2. Numeric methods: Decimal arithmetic, tolerance from config only, explanation states the percentage
   with 2 decimals. Text methods: LLM output must include a verbatim vendor quote verified against the
   source; unverifiable → `unclear`; no evidence → `missing`.
3. Tests for all four classes plus arbitration; document in `docs/architecture/compliance-engine.md`.
### 8.4 Add a unit or alias
Edit `config/units/aliases.yaml` (and Pint definitions in `engines/units/registry.py` only if Pint
lacks the unit). Ambiguous spellings (e.g. bare `bar`, `gpm`) must map to `ambiguous`, not to a guess.
Add conversion tests with hand-computed expected values.
### 8.5 Add an API endpoint
Router in `api/v1/`, DTOs in `schemas/`, logic in a service, audit for mutations, role dependency,
integration test (incl. 401/403 and audit row), then regenerate OpenAPI types.
### 8.6 Add a frontend page
Route module in `app/router.tsx` (lazy), page under `features/<x>/pages/`, hooks in `features/<x>/api.ts`,
shared UI from `components/common`. Add to the sidebar only when it works end-to-end against the API.
Vitest for non-trivial components; extend Playwright if it is on the happy path.
### 8.7 Add a migration
Change models → `uv run alembic revision --autogenerate -m "<msg>"` → review the script → upgrade and
downgrade locally → `uv run alembic check` → `test_migrations.py` green.
### 8.8 Change a prompt or model
Create a new versioned template (`*.v2.j2`), never edit a released one in place. Run the harness before
and after on the dev split; commit both reports; update ADR-0005 if the default model changes.

## 9. Testing obligations
- Every behaviour change ships with tests at the lowest sensible level (engine unit test first).
- `uv run poe check` and `npm run lint && npm run typecheck && npm test` must pass before you report done.
- Tests touching the DB use the Postgres test DB (never SQLite). Tests never call a real LLM unless
  marked `llm`. No network in tests.
- Worked-example regression (`tests/e2e/test_worked_example_p101.py`) must stay green.
- Never delete or weaken a failing test to make CI pass; fix the code or report the failure.

## 10. Documentation obligations
- Update the relevant `docs/architecture/*` or `docs/domain/*` page in the same change as the code.
- Significant or hard-to-reverse decisions → new ADR in `docs/adr/` (copy `0000-template.md`).
- New engineering judgement → `DA-nnn` + `OQ-nnn`. New REQ coverage → update `requirements.md`.
- Update `docs/project-management/status.md` when a success step changes state.
- Never edit `docs/archive/` or generated docs by hand.

## 11. Honesty rules and reporting
- Label every demo behaviour in data and UI (demo extractor, demo template, demo assumptions).
- Confidence scores come only from `engines/extraction/confidence.py`; never invent or randomise them.
- When reporting work, use this format: Implemented · Files changed · Tests run (command + result) ·
  Not done / partial · How to verify · Next step. Use the words "implemented and tested",
  "implemented, not tested", "partial" or "not started" precisely.
- Quote metrics only from a committed `reports/evaluation/**/metrics.json`, with its path.

## 12. Never
- Call or add dependencies for external LLM APIs; send project or vendor data off the machine/VM.
- Let an LLM produce, convert or compare an engineering number, or approve/resolve anything.
- Hardcode compliance results, dashboard numbers, demo outcomes or confidence values.
- Overwrite original values/files, delete audit rows, or bypass approval/immutability triggers.
- Auto-resolve conflicts, auto-approve an MDS, or release anything to vendors automatically.
- Reproduce licensed standard text or invent engineering requirements/thresholds.
- Put uploaded documents in public/static paths or log document contents.
- Commit secrets, `.env`, real client documents, or large binaries outside `datasets/`.
- Commit or push unless a human asked; never force-push `main`.
- Build a module as one giant component/file, or leave a visible button that does nothing.
- Edit generated files (`schema.d.ts`, `openapi.json`, `field-schema.md`, `rules-catalogue.md`,
  `datasets/synthetic/**`, `reports/evaluation/**`) by hand.

## 13. Stop and ask a human when
- A task needs an engineering value, tolerance, material, scoring formula or rule you were not given.
- The brief, the deck and an ADR conflict.
- A change would alter the frozen schema, the approval flow, audit guarantees or data retention.
- You cannot make tests pass without changing what they assert.
````

---

## 10. Open questions for the mentor (seed of the OQ log)

Each question comes with a labelled, editable demo assumption where one is needed.

| OQ | Question | Demo assumption until answered |
|---|---|---|
| OQ-001 | Agree POC metric targets and the exact matching rules for "field accuracy" | Targets as in the deck; matching per `metrics-definitions.md` |
| OQ-002 | Precision and rounding policy for converted values (528 USgpm = 119.92 m3/h, but the MDS shows 120). Which value do compliance checks use? | Store full precision; display per `precision.yaml`; checks use the approved MDS value. In the demo the engineer sets 120 m3/h explicitly with a reason (DA-002) |
| OQ-003 | Casing material and grade requirement for P-101 | DA-001: "ASTM A216 Gr. WCB" (demo assumption, editable) |
| OQ-004 | Hydrotest requirement: how "1.5 × MAWP" is represented; where MAWP comes from; whether a vendor's stated pressure is checked numerically | Text-clause check; MAWP not supplied (DA-003) |
| OQ-005 | Numeric tolerance per field (flow, head, power) | 0% tolerance, offered ≥ required for flow (deck rule) (DA-004) |
| OQ-006 | Motor: exact match or offered ≥ required for kW? Is IP ordering acceptable (IP56/IP65 vs IP55)? | Exact match for kW and IP (deck rule) (DA-005) |
| OQ-007 | Deviation severity scale and who assigns it | `major` / `minor` / `info`, assigned by the engineer; default `unassigned` |
| OQ-008 | TBE criterion formulas (how compliance, severity and completeness map to 0–100) | Formulas in `default_weights.yaml` marked demo; weights 50/30/20 |
| OQ-009 | Which API 610/682 and ASME B73.1 rule summaries (MRS) are in scope, written by the mentor | None; all rules demo |
| OQ-010 | Will an approved MDS template be supplied? | Built-in demonstration template |
| OQ-011 | Low-confidence threshold | 0.80 (DA-006) |
| OQ-012 | Which fields are mandatory for approval, and can approval proceed with warnings? | Blocking: unresolved conflicts plus required fields missing (DA-007) |
| OQ-013 | Does a team-controlled rented GPU VM count as "self-hosted"? | Yes, via SSH tunnel only |
| OQ-014 | Is Ollama-native grammar-constrained JSON acceptable in place of the Outlines library named in the deck? | Yes (ADR-0004) |
| OQ-015 | Is bare `gpm` ambiguous (US vs imperial)? Is bare `bar` ambiguous (g vs a)? | Both ambiguous: no conversion, flagged |
| OQ-016 | Plausibility ranges for unit-swap detection | None; detection relies on cross-document conflicts |
| OQ-017 | Who labels the gold MDS and compliance matrices independently, and who joins the time study? | Mentor review of team-prepared gold |
| OQ-018 | Approval model: single approver, or checker plus approver? | Single approver role (DA-008) |

---

## 11. Sources consulted (generic technical searches)
- [Ollama structured outputs docs](https://docs.ollama.com/capabilities/structured-outputs) and the [Ollama blog on structured outputs](https://ollama.com/blog/structured-outputs)
- [Outlines review with Ollama/llama.cpp](https://toolsworthtrying.com/tools/outlines/) (with Ollama, Outlines supports JSON Schema only)
- [Docling OCR engines](https://docling-project.github.io/docling/concepts/OCR/), [Docling installation](https://docling-project.github.io/docling/getting_started/installation/), [Docling pipeline options](https://docling-project.github.io/docling/reference/pipeline_options/)
- [Vite 8 announcement](https://vite.dev/blog/announcing-vite8)
- [shadcn/ui Tailwind v4 guide](https://ui.shadcn.com/docs/tailwind-v4), [shadcn manual installation](https://ui.shadcn.com/docs/installation/manual)
- [Ollama qwen3 4b-instruct-2507 tag](https://ollama.com/library/qwen3:4b-instruct-2507-q8_0/blobs/eade0a07cac7), [Ollama models by VRAM, 2026](https://www.stephane-robert.info/en/docs/developper/programmation/python/ollama-models-2026/), [Ollama Qwen sizes, 2026](https://www.agenticwire.news/article/ollama-qwen)

---

### Critical Files for Implementation
None of these exist yet, except the PDF, which is moved in task S-01.
- d:\Techgium\AGENTS.md (drafted in full in Section 9; plus d:\Techgium\CLAUDE.md containing `@AGENTS.md`)
- d:\Techgium\backend\config\field_schema\centrifugal_pump.v1.yaml (the M1 frozen schema that drives extraction, MDS, compliance and docs)
- d:\Techgium\backend\app\engines\units\convert.py (Pint normalisation with conversion records and the gauge/absolute rules)
- d:\Techgium\backend\app\jobs\worker.py (Postgres-backed job runner behind every extraction and compliance run)
- d:\Techgium\docs\archive\proposal\09368.pptx.pdf (moved from d:\Techgium\09368.pptx.pdf; the frozen spec source, next to d:\Techgium\docs\archive\build-brief-2026-12-08.md)
