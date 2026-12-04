# 01 — Architecture, Data Model & Cross-Module Flows

## 1. Architectural Style & Core Infrastructure

- **Pattern:** FastAPI **Modular Monolith** (`backend/app/main.py`) backed by **PostgreSQL 16** with **6 isolated logical schemas** (`ALL_SCHEMAS = ("core", "his", "lis", "pharmacy", "accountant", "hr")` in `backend/app/core_infra/database.py`).
- **Base Mixins (`backend/app/shared/base_model.py`):**
  - `UUIDPrimaryKeyMixin`: UUIDv4 primary keys on all tables.
  - `TimestampMixin`: UTC `created_at` / `updated_at`.
  - `UserAuditMixin`: `created_by` / `updated_by` FKs to `core.users.id`.
  - `SoftDeleteMixin`: `deleted_at` / `deleted_by` for master records (`AuditedMasterMixin = UUIDPrimaryKeyMixin + TimestampMixin + UserAuditMixin + SoftDeleteMixin + VersionMixin`).
  - `LedgerRecordMixin`: Append-only base (`UUIDPrimaryKeyMixin + TimestampMixin + UserAuditMixin`) for transactions.
  - `MONEY_TYPE = Numeric(18, 4)`, `QTY_TYPE = Numeric(18, 4)`, `RATE_TYPE = Numeric(10, 4)`.
- **Security & Auth (`backend/app/core_infra/security.py`, `backend/app/modules/core/services.py`):**
  - Passwords hashed with **Argon2id** (`argon2-cffi`) if installed, falling back to **bcrypt**.
  - Short-lived JWT Access Tokens (`HS256`, default 30 min) + opaque SHA-256 hashed Refresh Tokens stored in `core.refresh_tokens` with **token rotation and reuse detection** (replaying a rotated token revokes the entire `family_id`).
  - `encrypt_secret` / `decrypt_secret` (Fernet) exist in `security.py` using `FIELD_ENCRYPTION_KEY`, currently tested in unit tests only and not yet wired into any model column.
- **Settings Validation (`backend/app/core_infra/config.py`):**
  - Rejects empty `DATABASE_URL`, short `<32`-char `JWT_SECRET_KEY`, or any `CHANGE_ME` placeholder when `SAITECH_ENVIRONMENT != "test"`.
  - `effective_sync_url` derives a sync psycopg URL for Alembic (`backend/alembic/env.py`).

---

## 2. Database Schema Inventory (132 Tables Across 6 Schemas)

All models are imported in `backend/app/shared/model_registry.py` so `Base.metadata` and Alembic discover all 6 schemas.

### 2.1 `core` Schema (`backend/app/modules/core/models.py` — 15 tables)
`hospital_settings`, `branches`, `locations`, `users`, `roles`, `permissions`, `role_permissions`, `user_roles`, `user_locations`, `user_approval_levels`, `approval_logs`, `refresh_tokens`, `document_sequences`, `audit_logs`, `attachments`.

### 2.2 `his` Schema (`backend/app/modules/his/models.py` — 52 tables)
- **Master & Scheduling (7):** `patients`, `medical_services`, `service_packages`, `service_package_items`, `price_lists`, `price_list_items`, `doctor_schedules`.
- **Reception & Inpatient (6):** `bookings`, `wards`, `rooms`, `beds`, `admissions`, `bed_transfers`.
- **EMR & Nursing (8):** `encounters`, `icd_codes`, `encounter_diagnoses`, `discharge_summaries`, `clinical_orders`, `prescriptions`, `prescription_items`, `vital_signs`, `mar_schedules`, `mar_administrations` *(10 tables total across EMR/Nursing)*.
- **Operating Theatre (8):** `ot_theatres`, `surgeries`, `surgery_team_members`, `ot_preop_checklists`, `ot_anesthesia_records`, `ot_surgeon_notes`, `ot_consumables`, `pacu_records`.
- **Toggleable Specialty Modules (8):** `dialysis_sessions`, `ophthalmology_exams`, `endoscopy_reports`, `obgyn_deliveries`, `neonatology_newborns`, `cardiology_echo_reports`, `physiotherapy_sessions`, `nutrition_assessments` (guarded by `HospitalSettings.enabled_modules` via `ensure_specialty_enabled` in `services_clinical.py`).
- **Insurance, Billing & Commissions (13):** `insurance_companies`, `insurance_plans`, `insurance_plan_dept_rules`, `insurance_plan_drug_rules`, `patient_insurance_policies`, `insurance_preapprovals`, `insurance_claims`, `invoices`, `invoice_lines`, `insurance_claim_items`, `invoice_payments`, `doctor_commission_rules`, `doctor_commission_ledger`.

### 2.3 `lis` Schema (`backend/app/modules/lis/models.py` — 11 tables)
`test_categories`, `specimen_types`, `lab_tests`, `lab_panel_items`, `reference_ranges`, `lab_orders`, `lab_samples`, `analyzers`, `analyzer_test_mappings`, `device_messages`, `lab_results`.

### 2.4 `pharmacy` Schema (`backend/app/modules/pharmacy/models.py` — 25 tables)
- **Catalog & Stock:** `item_categories`, `dosage_forms`, `items` (`PharmacyItem`), `suppliers`, `batches`, `stock_ledger`.
- **Procurement & Movements:** `purchase_orders`, `purchase_order_items`, `goods_receipt_notes`, `grn_items`, `goods_delivery_notes`, `gdn_items`, `department_requisitions`, `requisition_items`, `stock_transfers`, `stock_transfer_items`, `stock_returns`, `stock_return_items`, `stocktakes`, `stocktake_items`.
- **POS & Subledger Payments:** `pos_customers`, `pos_sales`, `pos_sale_items`, `customer_payments`, `supplier_payments`.

### 2.5 `accountant` Schema (`backend/app/modules/accountant/models.py` — 15 tables)
`fiscal_years`, `fiscal_periods`, `accounts`, `cost_centers`, `posting_rules`, `journal_entries`, `journal_lines`, `cashboxes`, `bank_accounts`, `vouchers`, `cheque_books`, `cheques`, `fixed_asset_categories`, `fixed_assets`, `fixed_asset_transactions`.

### 2.6 `hr` Schema (`backend/app/modules/hr/models.py` — 14 tables)
`departments`, `employees`, `employee_documents`, `contracts`, `shifts`, `employee_shift_rosters`, `leave_types`, `leave_requests`, `missions`, `disciplinary_penalties`, `employee_loans`, `loan_installments`, `payroll_runs`, `payroll_items`.

---

## 3. Verified Cross-Module Integration Flows

1. **Location -> Cost Center Auto-Linking (`CoreAdminService.create_location` & `clean_seed.py`)**
   - Creating a location with `create_linked_cost_center=True` automatically creates a linked `accountant.cost_centers` row (`CC-<BRANCH>-<LOC>`), enabling departmental P&L filtering (`GET /api/v1/accountant/reports/income-statement?cost_center_id=...`).
2. **Physician Order -> LIS Order (`HisClinicalService.create_clinical_order`)**
   - If `order_type == "lab"` and `lab_test_ids` are passed, creates `his.clinical_orders` and invokes `LisService.create_lab_order`, expanding panel tests (`LabPanelItem`) into leaf tests and grouping `LabSample` barcodes by `specimen_type_id`.
3. **LIS Analyzer Daemon -> Lab Results (`backend/app/lis_worker/runner.py` & `processor.py`)**
   - `LisDeviceWorker` listens on configured `Analyzer.listen_port`s, handles framing (MLLP, ASTM ENQ/STX/ETX/EOT + mod-256 checksum, newline/ETX), logs every payload into `lis.device_messages`, resolves `AnalyzerTestMapping` (with `multiplier` and `unit_override`), evaluates age-in-days & gender `ReferenceRange` flags (`N`, `L`, `H`, `LL`, `HH`), and upserts `lis.lab_results` attributed to `analyzer.service_user_id`. Failed messages (`unmatched_sample`, `unmapped_codes`, `error`) remain retriable via `POST /api/v1/lis/device-messages/{id}/retry`.
4. **OT Consumable -> Pharmacy FEFO GDN -> GL (`HisClinicalService.consume_ot_item`)**
   - Records `his.ot_consumables` by calling `PharmacyService.create_gdn(..., movement_type="ot_consume")`, deducting non-expired batches in strict **FEFO** (`expiry_date ASC, created_at ASC`) order, writing `pharmacy.stock_ledger`, and posting `DR PHARMACY_COGS (target CC) / CR INVENTORY_ASSET (warehouse CC)`.
5. **HIS Split-Billing Invoice -> Doctor Commission -> HR Payroll -> GL (`HisBillingService` & `HrService`)**
   - `create_invoice` splits line totals using `InsurancePlanDeptRule` (location override -> category rule -> `100 - default_copay_pct`), posts `DR AR_PATIENT` + `DR AR_INSURANCE` / `CR HIS_REVENUE_DEFAULT (by CC)` + `CR TAX_PAYABLE`, and accrues `DoctorCommissionLedger` (`DR DOCTOR_COMMISSION_EXPENSE / CR DOCTOR_COMMISSION_PAYABLE`).
   - `generate_payroll_run` pulls `accrued` commissions for each doctor, deducts due `LoanInstallment`s and unapplied `DisciplinaryPenalty` entries, and `post_payroll_to_gl` posts GL and marks commissions `paid`.
6. **Clean Hospital Bootstrap (`backend/app/seeds/clean_seed.py`)**
   - Seeds zero transactional rows (0 patients, invoices, lab orders, batches, journals, employees), creates **43 permissions**, **11 roles**, `MAIN` branch + 5 default locations + linked cost centers, **27 `DocumentSequence` rows** initialized at `current_value=0` (so first generated code is `-000001`), 5 COA root accounts + **20 dynamic `PostingRule` mappings**, current-year `FiscalYear` + 12 `FiscalPeriod`s, and static lookup catalogs (`TestCategory`, `SpecimenType`, `LeaveType`).
