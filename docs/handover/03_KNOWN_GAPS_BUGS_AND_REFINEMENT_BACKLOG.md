# 03 — Known Gaps, Bugs & Prioritized Refinement Backlog

Every item below was verified by reading the repository source files and running checks.

---

## P0 — Critical Bugs & Environment Blockers (Fix First)

1. **Empty `backend/.venv` & System-Python Dependency Drift**
   - **Evidence:** `backend/.venv/Lib/site-packages` only contains `_virtualenv.py` / `_virtualenv.pth`. Tests currently only pass via global Python 3.10 using `tests/sqlite_shim.py` and older library versions (`fastapi 0.109.0`, `pydantic 2.5.3`, no `argon2-cffi`, no `asyncpg`, no `pytest`, no `mypy`).
   - **Action:** Recreate `backend/.venv` with `pyproject.toml` (`pip install -e ".[dev]"`), run `pytest` and `mypy`, and verify PostgreSQL 16 + Alembic `upgrade head` + `clean_seed` inside Docker or local Postgres (SQLite does not test Postgres-specific locking, types, or `CREATE SCHEMA`).
2. **LIS Serial Analyzers Never Start in `lis_worker/runner.py`**
   - **Evidence:** In `backend/app/lis_worker/runner.py` lines 139–144, `analyzers` is queried with `Analyzer.transport == "tcp_server"`. Line 168 passes that same `analyzers` list to `_start_serial_bridges(analyzers)`, where line 181 checks `if analyzer.transport == "serial"`, which can never be true.
   - **Action:** Query all active analyzers (`tcp_server`, `tcp_client`, `serial`) separately or filter after loading all active `Analyzer` rows; also implement `tcp_client` transport (allowed by `CheckConstraint`) and periodic DB polling/reload for newly added analyzers + disconnect status tracking.
3. **Inpatient Bed Dead-End (`"cleaning"` -> `"available"` Missing)**
   - **Evidence:** `HisClinicalService.transfer_bed` (`services_clinical.py:418`) and `discharge_patient` (`services_clinical.py:449`) set `bed.status = "cleaning"`, while `admit_patient` (`line 375`) and `transfer_bed` (`line 415`) require `bed.status == "available"`. No endpoint exists in `his/router.py` to mark a bed clean/`available`.
   - **Action:** Add `POST /api/v1/his/beds/{bed_id}/status` (or `/mark-clean`) and a `GET /api/v1/his/beds` endpoint.
4. **FEFO Race Condition Under Concurrent PostgreSQL Transactions**
   - **Evidence:** `FefoAllocationService.allocate_and_deduct` (`pharmacy/services.py:83-97`) selects `Batch` rows without `with_for_update()`. Two concurrent POS sales or GDNs can allocate the same batch quantity simultaneously.
   - **Action:** Add `.with_for_update()` on `Batch` queries when `dialect.name == "postgresql"` (and check `DocumentSequenceService` / `PosCustomer.current_balance` concurrency too).
5. **HR Payroll GL Posting Bug (`post_payroll_to_gl`) & Loan GL Gap**
   - **Evidence:** `HrService.post_payroll_to_gl` (`hr/services.py:413-434`) computes `salary_expense = run.total_net - comm_total` and only emits `if salary_expense > 0:`.
     - If an employee has loan/penalty/tax deductions, those deductions are silently omitted from GL rather than credited to Employee Loan Receivable / Tax Payable / Penalty Income.
     - If `comm_total > run.total_net` (or `salary_expense <= 0`), the `DR` line is skipped and `GlPostingService.post_journal` raises `UnbalancedJournalError`!
     - `create_loan` also posts no GL disbursement entry.
   - **Action:** Compute GL lines from `gross - comm_total` (Payroll Expense), `comm_total` (Doctor Commission Payable debit), and credit `PAYROLL_PAYABLE` (`total_net`), `LOAN_RECEIVABLE` (`loan_ded`), `TAX_PAYABLE` (`tax_ded`), and `PENALTY_OTHER_INCOME` (`pen_ded`), ensuring exact double-entry balance for any deduction combination.
6. **POS Header Discount + Tax GL Edge Case (`create_pos_sale`)**
   - **Evidence:** In `pharmacy/services.py:910-989`, `tax_total` is computed on line items before subtracting header `payload.discount_amount`, and `grand_total = max(0, subtotal - total_discount + tax_total)` while GL uses `net_sales = grand_total - tax_total`. If `payload.discount_amount > subtotal`, `net_sales < 0` and gets skipped, producing an unbalanced journal. Also `create_stock_return` posts no GL journal entry.
   - **Action:** Pro-rate header discount across lines before tax or track explicit `SALES_DISCOUNT` GL contra-revenue account, forbid discount > subtotal, and add GL posting to `create_stock_return`.
7. **Barcode SVG Is Visual-Only, Not Real Code128**
   - **Evidence:** `BarcodeLabel` in `frontend/src/components/print/PrintTemplates.tsx:16-20` generates bar widths from `charCode % 3`, which physical barcode scanners cannot decode.
   - **Action:** Replace with a real Code128 encoder (e.g., `bwip-js`, `jsbarcode`, or clean pure-TS Code128B table) so MRNs, sample tubes, and POS receipts scan reliably.

---

## P1 — High-Priority Functional & Security Gaps

1. **Missing Backend `GET` / List / Read Endpoints Needed by Frontend**
   - `his`: Missing `GET` routes for `encounters`, `icd-codes`, `prescriptions`, `wards`, `rooms`, `beds`, `admissions`, `vitals`, `mar/schedules`, `ot/theatres`, `ot/surgeries`, `specialties/*`, `insurance/companies`, `insurance/plans`, `insurance/patient-policies`, `insurance/preapprovals`, `insurance/claims`, `commissions/rules`, `invoices`, `invoices/{id}/payments`.
   - `pharmacy`: Missing `GET` routes for `dosage-forms`, `purchase-orders`, `grns`, `gdns`, `transfers`, `returns`, `stocktakes`, `stock-ledger`, `pos/sales`, plus requisition routes (`DepartmentRequisition` exists in `PharmacyService.create_requisition` but is unmounted in `pharmacy/router.py`).
   - `accountant`: Missing `GET` routes for `fiscal-years`, `posting-rules`, `cashboxes`, `bank-accounts`, `vouchers`, `cheque-books`, `cheques`, `fixed-asset-categories`, `fixed-assets`, plus Fiscal Year creation and Period Close/Reopen endpoints.
   - `hr`: Missing `GET` routes for `departments`, `contracts`, `shifts`, `leave-types`, `leaves`, `missions`, `penalties`, `loans`, `payroll/runs`.
   - `his/services_billing.py`: `HisBillingService.decide_preapproval` is implemented in service layer (`line 118`) but not exposed in `his/router.py`. Insurance claim settlement/payment (`AR_INSURANCE` clearing) and invoice credit-note/cancellation are missing.
2. **Complete Frontend Workflows (Closing the ~70% UI Gap)**
   - Build interactive screens for `/his/inpatient`, `/his/ot`, `/his/physician` (encounters, orders, e-Rx, 8 specialty forms), `/his/reception` (bookings, check-in, insurance policies, HIS invoicing & receipts), `/lis` (order creation, sample collect/receive/reject, manual result entry, verify/release), `/pharmacy/pos` (cart controls, discounts, credit/split customers, Rx fulfillment), `/pharmacy/inventory` (PO, GRN, GDN, transfer, stocktake, returns), `/accountant` (journals, reversals, vouchers, cheques, fixed assets), `/hr` (onboarding, contracts, leaves, loans, payroll runs, bank sheet), and `/admin` (branches, locations, roles, permissions, users, `UserLocations`, `UserApprovalLevels`, audit logs).
   - Enforce RBAC permission checks in `AppShell` navigation and UI actions, and redirect/block `/his/*`, `/lis`, `/hr` routes cleanly when `app_mode === "pharmacy"`.
3. **Security, Access Control & Data Integrity Hardening**
   - **Self-service Password Change (`must_change_password`)**: `clean_seed` sets `must_change_password=True` on `admin`, but `/api/v1/auth/change-password` does not exist and frontend does not enforce it.
   - **Location Scoping Enforcement**: `AccessControlService.require_location_access` is called in `pharmacy` (except `list_batches` / `list_expiring_batches` read queries), but NOT in `his`, `lis`, or `accountant` endpoints/services. Also add branch scoping checks across multi-branch queries.
   - **Policy Ownership & Expiry Check**: `HisBillingService.create_invoice` (`services_billing.py:238`) should verify `policy.patient_id == payload.patient_id`, `valid_from <= today <= valid_to`, and `per_visit_limit` / `annual_limit`.
   - **Atomic Clinical Order + Lab Order**: `HisClinicalService.create_clinical_order` (`services_clinical.py:282-298`) commits twice; unify into a single DB transaction (`commit=False` helper on `LisService`).
   - **Field Encryption Wiring**: `FIELD_ENCRYPTION_KEY` is validated lazily and `encrypt_secret`/`decrypt_secret` are unused in production models/services (e.g., analyzer credentials or patient sensitive fields if required).
   - **Attachments Upload/Download**: `core.attachments` table and `STORAGE_LOCAL_DIR` exist without upload/download endpoints (referenced by `EmployeeDocument`, `EndoscopyReport`, `CardiologyEchoReport`).

---

## P2 — Engineering Quality, Migrations, Infra & Tests

1. **Ruff & Mypy Cleanliness**
   - Fix all **212 ruff violations** (`python -m ruff check app tests`), enforce `mypy app` passing cleanly, and configure frontend ESLint/Prettier checks.
2. **Proper Alembic Migrations**
   - `0001_initial_saitech_his.py` calls `Base.metadata.create_all`; convert/keep explicit Alembic autogenerated DDL migrations for safe schema evolution and rollbacks.
3. **Document Sequence Yearly Reset & Audit Trail Coverage**
   - `DocumentSequenceService.next_number` defaults `fiscal_year=0` everywhere even though `clean_seed` marks 25 sequences `reset_policy="yearly"`. Auto-resolve current year when `reset_policy == "yearly"` and auto-provision sequence row if missing.
   - Expand `AuditService` coverage (or SQLAlchemy `after_flush` audit hook) so mutations in `pharmacy`, `his`, `hr`, and `accountant` are consistently audited.
   - Note `ApprovalLog` table exists in `core/models.py` but is not written by PO approval or leave decision yet.
4. **Redis & Worker Readiness**
   - `redis` service and `REDIS_URL` are configured in Compose/settings but unused; either wire Redis (e.g. token revocation cache, rate limiting, live LIS device status/SSE/WebSocket pubsub) or document why it's reserved.
   - `LIS_TCP_PORTS` in `.env` is parsed in `config.py` but unused by `runner.py`.
5. **Test Coverage Expansion**
   - Add real **PostgreSQL 16** CI/integration test run (not only SQLite shim).
   - Add negative/edge-case tests: concurrent FEFO stock depletion, unauthenticated/unauthorized 401/403 checks across all routers, invalid status transitions, double-reversal prevention, `UserLocations` isolation across branches, ASTM multi-frame `ETB` continuation, LIS `serial` & `tcp_client`, and frontend E2E tests (Playwright) + `npm run typecheck && npm run build`.

---

## P3 — Nice-to-Have / Future Enhancements

- Real WebSocket/SSE live notifications in `/lis` Raw Monitor and `/his/physician` Outpatient Queue.
- Patient/Encounter unified EMR timeline view, PDF export endpoint on backend (or browser print polish), and `HospitalSettings.logo_path` image upload & display in `AppShell` and `PrintTemplates`.
- Automated backup/restore docs for PostgreSQL + `saitech_storage` volume.
