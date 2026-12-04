# Saitech HIS — AI Handover & Continuation Guide

> **Purpose:** Complete technical handover package for any AI coding assistant (Claude, GPT/Codex, Gemini, Cursor, Windsurf, etc.) taking over this repository to review, fix bugs, close backend/frontend gaps, and bring the system to production readiness.

---

## 1. What This Project Is

Despite the parent directory name (`his_product` under `D:\odoo modules\his_product`), this repository is **not** an Odoo module. It is a standalone, full-stack **Saitech HIS — Healthcare ERP, LIS Middleware, Accountant & Saitech Pharmacy** suite consisting of:

1. **Backend API (`backend/app/main.py`)**: Python **FastAPI Modular Monolith** with SQLAlchemy 2.0 async ORM, Pydantic v2 schemas, JWT + rotating refresh tokens, Argon2id/bcrypt password hashing, Fernet field encryption helpers, and **6 logical PostgreSQL 16 schemas** (`core`, `his`, `lis`, `pharmacy`, `accountant`, `hr`) totaling **132 tables** and **139 HTTP endpoints**.
2. **Dual Deployment Modes (`SAITECH_APP_MODE`)**:
   - `his` (default): Mounts all 7 routers (`auth`, `core`, `pharmacy`, `accountant`, `his`, `lis`, `hr`).
   - `pharmacy`: Mounts only `auth`, `core`, `pharmacy`, and `accountant` (hides clinical `his`, `lis`, `hr` endpoints and hides clinical nav links in the frontend).
3. **LIS Device Integration Worker (`backend/app/lis_worker/`)**: Standalone async TCP/IP (and optional serial) daemon parsing HL7 v2 (`ORU^R01`, `OUL^R22` over MLLP), ASTM E1381/E1394, Sysmex XP-300 (`D1U`/`D2U`/ASTM/KV), Mindray BC-3000 Plus, Mindray BS-200, Zybio Z3, and EMD22 protocols into `lis.lab_results` with a retriable raw message log (`lis.device_messages`).
4. **Frontend (`frontend/`)**: **Next.js 15** (React 19, TypeScript, Tailwind CSS) bilingual **Arabic RTL (default) / English LTR** UI with keyboard hotkeys (`F2`, `F4`, `F8`, `F9`, `F10`) and CSS print layouts (A4, 80mm thermal POS receipt, 50x25mm barcode labels).

---

## 2. Handover Document Map (Read in Order)

| File | Contents |
| :--- | :--- |
| [HANDOVER.md](./HANDOVER.md) | Executive overview, verified runtime/tooling reality check, quickstart commands, and repo map. |
| [docs/handover/01_ARCHITECTURE_AND_SCHEMA.md](./docs/handover/01_ARCHITECTURE_AND_SCHEMA.md) | Architecture, 6-schema database inventory (all 132 models), cross-module workflows, GL posting engine, RBAC, and `clean_seed`. |
| [docs/handover/02_API_AND_FRONTEND_INVENTORY.md](./docs/handover/02_API_AND_FRONTEND_INVENTORY.md) | Exact inventory of all 139 backend routes, LIS parsers, and page-by-page frontend implementation status (what works vs read-only vs stub). |
| [docs/handover/03_KNOWN_GAPS_BUGS_AND_REFINEMENT_BACKLOG.md](./docs/handover/03_KNOWN_GAPS_BUGS_AND_REFINEMENT_BACKLOG.md) | Prioritized (`P0`–`P3`) audit of verified bugs, concurrency/accounting issues, missing endpoints, missing UI screens, and test/CI gaps. |
| [docs/handover/04_AI_REVIEW_AND_REFINING_PROMPT.md](./docs/handover/04_AI_REVIEW_AND_REFINING_PROMPT.md) | Ready-to-use Master Prompt + phase-by-phase execution prompts to instruct an AI model to audit and refine the system interactively. |

---

## 3. Verified Workspace State & Environment Reality Check

These observations were directly verified by inspecting the files and running checks on **2026-12-04**:

- **Version Control**: Initialized Git repository on branch `main` with a clean baseline commit (including these handover docs) so incoming AI edits can be diffed and reviewed safely.
- **Backend Virtualenv (`backend/.venv`)**: Exists, **but is empty** (only `_virtualenv.pth` and `_virtualenv.py`; no `pip` or packages installed).
  - Running `backend\.venv\Scripts\python.exe tests/run_tests.py` fails with `ModuleNotFoundError: No module named 'cryptography'`.
- **System Python (`C:\Program Files\Python310\python.exe`, Python 3.10.11)**:
  - `cd backend && python tests/run_tests.py` currently passes **14 / 14** tests (`Summary: 14 passed, 0 failed`).
  - **Important Caveat:** The tests run against an **in-memory SQLite shim** (`backend/tests/sqlite_shim.py` faking `aiosqlite` because `aiosqlite` and `asyncpg` are not installed in system Python), NOT against PostgreSQL 16.
  - System Python has older package versions than `backend/pyproject.toml` (e.g., `fastapi 0.109.0` vs `>=0.115.0`, `pydantic 2.5.3` vs `>=2.9.0`, `PyJWT 2.8.0` vs `>=2.9.0`, and `argon2-cffi` is absent so `security.py` falls back to `bcrypt`).
- **Backend Linter (`ruff`)**: `cd backend && python -m ruff check app tests` currently reports **212 errors** (mostly `E501` line length > 100 and `UP037` quoted return annotations; `53` auto-fixable). `mypy` is not installed in system Python.
- **Frontend (`frontend/`)**:
  - `frontend/node_modules` does **not** exist yet (`npm install` has not been run locally), so `npm run typecheck`, `npm run lint`, and `npm run build` have **not** been executed or verified locally yet.
  - There are **zero** automated frontend tests.
- **Docker / PostgreSQL / Redis**: Defined in `docker-compose.yml` (`postgres:16-alpine`, `redis:7-alpine`, `backend`, `lis_worker`, `frontend`). Note: `.env` does not exist yet (only `.env.example`), and `redis` is not yet referenced anywhere in `backend/app/` application logic.

---

## 4. Current Completion Snapshot

| Layer | Status | Reality Summary |
| :--- | :--- | :--- |
| **Database Models & Schemas** | ~95% designed | 132 ORM models across 6 schemas; `0001_initial_saitech_his.py` uses `Base.metadata.create_all` rather than explicit DDL ops. |
| **Backend Core / Auth / Seed** | ~85% complete | Login, refresh rotation + reuse detection, RBAC, `UserLocation`, `UserApprovalLevel`, `clean_seed`, sequences. Missing self-service change-password & attachment upload/download routes. |
| **Backend LIS & Worker** | ~80% complete | 7 protocol parsers + retry queue + flagging work in unit/API tests. `runner.py` has a bug blocking `serial` analyzers, lacks `tcp_client` & dynamic analyzer reload. |
| **Backend Pharmacy & POS** | ~80% complete | PO, GRN+GL, GDN+GL, FEFO allocation, Transfers, Stocktake+GL, POS+GL work. Missing `WITH FOR UPDATE` locking, stock return GL, requisition endpoints, and most `GET` list endpoints. |
| **Backend HIS / OT / Billing** | ~75% complete | Rich clinical & billing `POST` services (encounters, MAR, OT consumables->GDN, 8 toggleable specialties, split-billing, commissions, claim export). Missing bed-cleaning->available transition, preapproval decision route, and nearly all `GET` list endpoints. |
| **Backend Accountant & HR** | ~75% complete | Double-entry `GlPostingService`, Trial Balance, P&L (with Cost Center filter), Balance Sheet, Fixed Assets depreciation, HR loans, Payroll -> Doctor Commission import -> GL. Missing fiscal period management UI/API, payroll deduction GL breakdown bug, and `GET` list endpoints. |
| **Frontend UI (Next.js 15)** | ~30% complete | Login/Dashboard, Reception (patients only), LIS (orders/A4/mapping/raw monitor), Pharmacy POS (basic cash), Pharmacy Inventory (read-only), Accountant (read-only reports), Admin (settings/sequences) exist. Physician, Inpatient, OT, HR are read-only/placeholder pages; Barcode SVG is visual-only (not scannable Code128). |

---

## 5. Repository Layout

```text
.
├── .env.example                 # Required env template (no .env checked in)
├── .gitignore
├── Makefile                     # up, up-pharmacy, down, logs, seed-clean, test
├── README.md
├── docker-compose.yml           # postgres:16, redis:7, backend, lis_worker, frontend
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml           # Dependencies, pytest, ruff, mypy config
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py               # Creates 6 schemas on PostgreSQL; version table in core
│   │   └── versions/0001_initial_saitech_his.py
│   ├── app/
│   │   ├── main.py              # FastAPI app factory, lifespan, mode-based router mounting
│   │   ├── core_infra/          # config.py, database.py, security.py
│   │   ├── shared/              # base_model.py (mixins), exceptions.py, model_registry.py
│   │   ├── seeds/clean_seed.py  # Blank hospital/pharmacy initializer & --reset CLI
│   │   ├── lis_worker/          # Async TCP/Serial listener + processor + 7 protocol parsers
│   │   └── modules/
│   │       ├── core/            # Auth, RBAC, UserLocations, ApprovalLevels, Sequences, Audit
│   │       ├── his/             # Patients, Bookings, EMR, Inpatient, OT, 8 Specialties, Insurance, Billing
│   │       ├── lis/             # Lab catalog, Orders, Samples, Results, Analyzers, DeviceMessages
│   │       ├── pharmacy/        # Items, Batches (FEFO), Procurement, Transfers, Stocktake, POS
│   │       ├── accountant/      # COA, CostCenters, GL Engine, Vouchers, Cheques, Fixed Assets, Statements
│   │       └── hr/              # Departments, Employees, Contracts, Leaves, Loans, Payroll -> GL
│   └── tests/
│       ├── conftest.py          # Ephemeral SQLite 6-schema test harness
│       ├── run_tests.py         # Standalone asyncio test runner (works without pytest)
│       ├── sqlite_shim.py       # Stdlib sqlite3 shim pretending to be aiosqlite
│       └── test_phase*.py       # 4 integration/unit test modules (14 test functions)
└── frontend/
    ├── Dockerfile
    ├── next.config.ts           # output: "standalone"
    ├── package.json             # Next 15, React 19, Tailwind 3, lucide-react
    ├── tailwind.config.ts
    ├── tsconfig.json
    └── src/
        ├── lib/                 # api.ts (JWT + refresh), i18n.tsx (ar/en), hotkeys.ts
        ├── components/          # layout/AppShell.tsx, print/PrintTemplates.tsx
        └── app/                 # 12 App Router pages (/, /admin, /accountant, /hr, /lis, /his/*, /pharmacy/*)
```

---

## 6. Quick Commands for Incoming AI Agents

```powershell
# 1. Run existing backend tests (uses system Python + SQLite shim currently)
cd backend
python tests/run_tests.py

# 2. Check backend lint (expect 212 warnings/errors until fixed)
python -m ruff check app tests

# 3. Recommended: rebuild a real backend venv before testing PostgreSQL / alembic
python -m venv .venv --clear
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 4. Install & verify frontend (Node 22+ / npm are available)
cd ..\frontend
npm install
npm run typecheck
npm run lint
npm run build
```
