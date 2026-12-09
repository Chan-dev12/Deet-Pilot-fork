# Architecture overview (MVP)

## Shape

DataSheet Pilot is a **modular monolith** made of two deployables (D1):

| Part | Tech | Location |
|---|---|---|
| Backend API | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2, Pint, openpyxl, pdfplumber, ReportLab, httpx | `backend/` |
| Frontend SPA | React 19, TypeScript (strict), Vite, Tailwind CSS v4, React Router 7, TanStack Query, lucide icons | `frontend/` |
| Database | SQLite by default (`backend/var/`), PostgreSQL 17 supported (`compose.yaml`) | – |
| File store | Content-addressed blobs (sha256) under `DSP_STORAGE_DIR` | `backend/var/storage` |
| Local LLM (optional) | Ollama on localhost; JSON-schema constrained output, temperature 0 | outside the repo |

```mermaid
flowchart TB
  UI["React SPA<br/>13 sections"] -- "/api/v1 (JSON, cookie session)" --> API
  subgraph Backend
    API["api/v1 routers<br/>HTTP + roles + problem+json"] --> SVC["services<br/>transactions, audit, jobs"]
    SVC --> ENG["engines (pure)<br/>ingestion · units · extraction · rules · mds ·<br/>compliance · clarifications · tbe"]
    SVC --> EXP["exports<br/>openpyxl / ReportLab"]
    SVC --> DB[("SQLite / PostgreSQL")]
    SVC --> FS[("blob storage")]
    ENG -. "injected provider<br/>(optional)" .-> LLM["app/llm<br/>Ollama + egress guard"]
  end
  LLM -. "localhost only" .-> OLL["Ollama"]
  CFG["backend/config/*.yaml<br/>schema · units · rules · items · phrases ·<br/>templates · TBE · demo assumptions"] --> ENG
```

## Layer rules

1. **Routers** (`app/api/v1/*`):
   - parse requests (Pydantic models with `extra="forbid"`);
   - check roles (`viewer < engineer < approver < admin`);
   - call one service function;
   - commit, and start jobs after the commit.
2. **Services** (`app/services/*`):
   - own the business transaction;
   - write `audit_logs` rows in the **same** transaction;
   - enforce state machines (MDS revision, TBE);
   - convert ORM rows to engine DTOs and back.
3. **Engines** (`app/engines/*`) are **pure functions** over the DTOs in `app/engines/types.py` and the YAML config.
   - They never import SQLAlchemy, FastAPI or the models.
   - They receive the LLM provider as an argument (`None` means no AI).
   - This makes them unit-testable without a database.
4. **Exports** (`app/exports/*`) turn pre-formatted DTOs (`app/exports/types.py`) into xlsx/pdf bytes. They never
   compute engineering values.

## Main flows

| Step | Flow |
|---|---|
| Upload and extraction | `POST /projects/{pid}/documents` → magic-byte checks → blob stored → `processing_jobs` row → background thread runs `ingestion.read_document` → `extraction.extract` → persist `source_references` + `extracted_fields` → `detect_conflicts` across the tag's documents → `field_conflicts`. |
| Draft MDS | For every MDS field: take the conflict winner (if resolved) or `mds.choose_candidate`, apply display precision, compute attention flags (low confidence, unit flags, AI/no-AI method, demo assumptions), propose derivations (`rules.propose_derivations`), run validation (`rules.run_validation`), and hash the content. |
| Approval | `submit` checks the gate (D12). `approve` needs the approver role, a different user, and the same content hash. The previous approved revision becomes `superseded`, and the ORM guard blocks any later change. |
| Compliance | A vendor offer is pinned to the latest approved revision. A run extracts the offer (`role=vendor_offer`) and calls `compliance.evaluate_offer` (5 active items, deterministic checks, hedge/negation lexicon, evidence predicate). It stores results, checks, clarifications (`clarifications.generate`) and deviations. |
| TBE | Uses each offer's current run with effective classifications and confirmed or proposed severities. Calls `tbe.score`. The TBE is provisional (unranked) while any result or severity is unconfirmed. Submit and approve follow. |

## Where the "AI" is, and what happens without it

| Stage | With Ollama running and `DSP_LLM_MODEL` set | Without |
|---|---|---|
| Extraction | Deterministic matcher first. The LLM is used only for fields still missing, and each answer is verified at token level against the cited row (`llm_structured`). | Generic pattern fallback (`pattern_fallback`, "Rule-based extraction (no AI)"). |
| Compliance text clauses | The LLM may only make a result *more conservative*. It never sets Compliant or Deviating for a number, code or material. | Lexicon only ("Pattern check (no AI)"). |

The provider is reachable only on loopback hosts (`DSP_LLM_ALLOWED_HOSTS`; egress guard, D24).

## Jobs

`processing_jobs` records each long-running task:
- `extract_document` for a document;
- `compliance_run` for a vendor offer.

The MVP runs them in a daemon thread behind a process-wide lock (SQLite has one writer). Tests set
`DSP_JOBS_INLINE=true`. The UI polls `GET /jobs/{id}`. A separate worker process is a Stage 1 item.

## Security

- Local users have PBKDF2-SHA256 hashes and an opaque session token. The token is stored hashed and sent in an
  HttpOnly, SameSite=Strict cookie.
- Uploads are limited to `.xlsx` and `.pdf` by magic bytes. Macro-enabled files, OLE files (`.xls`, encrypted) and
  encrypted PDFs are rejected. The size limit is 50 MB.
- Files are streamed only through authenticated endpoints. There are no public URLs.
- Errors are RFC 9457 `application/problem+json`.
- The audit log is append-only (ORM guard; DB triggers are a Stage 1 item).

See also [data-model.md](data-model.md) and the HTTP contract in [api.md](api.md).
