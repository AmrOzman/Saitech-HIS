# 04 — Ready-to-Use AI Review & Refining Prompts

Use the **Master Prompt** below when handing this project over to another AI coding agent/model (e.g., Claude Code, Cursor, Codex, Windsurf, or Gemini) so it systematically reviews, fixes bugs, completes missing endpoints/UI, and verifies everything end-to-end with you.

---

## Option 1: Master Review & Refining Prompt (Copy & Paste)

```markdown
You are taking over an existing full-stack project in this workspace (`Saitech HIS` — FastAPI Modular Monolith + PostgreSQL 16 + Redis + Async LIS Device Worker + Next.js 15 Bilingual Arabic RTL / English LTR Frontend).

### Step 1 — Grounded Onboarding & Verification (Read Before Editing)
1. Read `HANDOVER.md` and all files inside `docs/handover/` (`01_ARCHITECTURE_AND_SCHEMA.md`, `02_API_AND_FRONTEND_INVENTORY.md`, `03_KNOWN_GAPS_BUGS_AND_REFINEMENT_BACKLOG.md`).
2. Independently verify the current workspace state by inspecting the actual code and running:
   - Backend tests & lint (`cd backend && python tests/run_tests.py` and `ruff check app tests`)
   - Frontend dependency/build status (`cd frontend && npm run typecheck` if installed)
   - Check whether Docker / PostgreSQL 16 / Python `.venv` are available on this machine.
3. Do NOT assume the handover docs are exhaustive—audit the actual source code in `backend/app/` and `frontend/src/` to confirm every issue and spot anything else.

### Step 2 — Present Your Audit & Confirm Execution Plan With Me
Before making large edits:
1. Summarize your findings concisely:
   - What already works and passed verification.
   - Any additional bugs, security gaps, schema mismatches, or UX issues you found beyond `docs/handover/03_KNOWN_GAPS_BUGS_AND_REFINEMENT_BACKLOG.md`.
2. Ask me concise clarifying questions where product decisions are needed (for example: whether we are targeting Full `his` mode first or Standalone `pharmacy` mode, local Docker Compose vs native Postgres/Node, which clinical/UI modules are highest priority for Phase 1 go-live).
3. Propose a phased, prioritized refining roadmap (`P0 Critical Bugs -> P1 Backend/Security Gaps -> P2 Frontend Complete Workflows -> P3 Postgres & E2E Verification`) and wait for my confirmation (or proceed with P0 if I tell you to go ahead).

### Step 3 — Non-Negotiable Engineering Rules While Refining
- **Financial & Stock Invariants:**
  - Every `GlPostingService.post_journal` call MUST be strictly balanced (`SUM(debit) == SUM(credit)`). Fix HR `post_payroll_to_gl`, Pharmacy POS header discount + tax GL, and Stock Return GL without breaking existing tests.
  - All stock deductions MUST follow strict non-expired **FEFO** (`expiry_date ASC, created_at ASC`) with PostgreSQL row-level locking (`with_for_update()` when dialect is PostgreSQL).
- **Zero Hardcoding & Clean Onboarding:**
  - Keep `clean_seed` cleanly resetting all sequences to `0` (first doc = `1`) with zero hardcoded user/branch/account IDs or plaintext secrets.
- **Security & Access Control:**
  - Enforce RBAC (`require_permissions`), `UserLocations`, `UserApprovalLevel`, branch isolation, and `must_change_password` consistently across endpoints.
  - Keep all SQL parameterized via SQLAlchemy ORM; validate uploads/attachments safely if implemented.
- **Bilingual RTL/LTR & Print Quality:**
  - Support both Arabic (`dir="rtl"`) and English (`dir="ltr"`) cleanly in every new/refined UI component.
  - Replace the visual-only SVG in `BarcodeLabel` with a real scannable Code128 encoder.
- **Verification Gate After Every Phase:**
  - Backend: fix all `ruff` errors, pass `pytest` / `tests/run_tests.py`, and validate against real PostgreSQL 16 + `alembic upgrade head` (not only the SQLite shim).
  - Frontend: `npm run typecheck`, `npm run lint`, and `npm run build` must succeed with zero errors, plus smoke-test key user flows in the browser.

Start now with Step 1 and Step 2. Do not make code edits until you finish the audit and align with me on priorities.
```

---

## Option 2: Phased Follow-Up Prompts (Optional)

If you prefer smaller, controlled iterations after the initial audit, send these one by one:

### Phase A — Environment, P0 Bugs & Real Postgres Baseline
> Fix all P0 items from `docs/handover/03_KNOWN_GAPS_BUGS_AND_REFINEMENT_BACKLOG.md` and any P0 issues you found in your audit:
> 1. Set up a clean Python `.venv` matching `backend/pyproject.toml`, ensure `pytest`, `ruff`, `mypy`, and PostgreSQL/Docker run cleanly, and fix all `ruff` violations.
> 2. Fix `lis_worker/runner.py` serial analyzer loading bug (`transport == "serial"` filtered out) and add `tcp_client` / dynamic reload support.
> 3. Fix inpatient bed `"cleaning"` -> `"available"` lifecycle gap.
> 4. Add PostgreSQL `with_for_update()` FEFO row locking in `FefoAllocationService`.
> 5. Fix `HrService.post_payroll_to_gl` deduction GL breakdown & imbalance risk, plus `PharmacyService` POS header-discount/tax GL edge case and `create_stock_return` GL posting.
> 6. Add comprehensive regression tests for every fix and verify everything passes on both `tests/run_tests.py` and PostgreSQL 16.

### Phase B — Missing Backend Endpoints, Auth & Security Hardening
> Close the P1 backend and security gaps:
> 1. Add all missing `GET` list/detail endpoints across `his`, `pharmacy`, `accountant`, and `hr` needed for full UI operation, plus `POST /auth/change-password`, `POST /his/insurance/preapprovals/{id}/decide`, `DepartmentRequisition` endpoints, Fiscal Year/Period management, and Attachment upload/download (`/core/attachments`).
> 2. Enforce `AccessControlService.require_location_access` and branch scoping consistently, make `create_clinical_order` + `create_lab_order` atomic, validate insurance policy ownership/dates/limits on invoice creation, and fix yearly `DocumentSequence` auto-rollover.
> 3. Run full backend test suite + `ruff` + `mypy` and summarize all new/updated endpoints.

### Phase C — Complete Frontend UI & Scannable Print Templates
> Upgrade all Next.js pages in `frontend/src/app/` from read-only/placeholder views into complete, bilingual (Arabic RTL / English LTR), RBAC-aware operational workspaces connected to the backend APIs:
> 1. Fix `BarcodeLabel` to output valid scannable Code128 barcodes.
> 2. Complete `/admin` (users, roles, permissions, branches, locations, `UserLocations`, `UserApprovalLevels`, audit logs) and `/` (`must_change_password` flow + live KPIs).
> 3. Complete `/pharmacy/pos` (cart qty +/-/remove, discounts, credit/split customers, Rx lookup) and `/pharmacy/inventory` (items, suppliers, PO, GRN, GDN, transfers, stocktake, returns).
> 4. Complete `/his/reception`, `/his/physician`, `/his/inpatient`, `/his/ot`, `/lis`, `/accountant`, and `/hr`.
> 5. Verify `npm run typecheck`, `npm run lint`, and `npm run build` pass cleanly, and run browser E2E checks against the running backend.
