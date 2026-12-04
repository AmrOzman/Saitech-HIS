# 02 — Complete Backend API & Frontend Inventory

## 1. Backend HTTP Routes (139 Total)

All versioned API endpoints are mounted under `/api/v1` in `backend/app/main.py`.

### 1.1 Health & Auth (`app/main.py` & `app/modules/core/router.py`) — 5 routes
Always mounted regardless of `SAITECH_APP_MODE`:
- `GET /health`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`

### 1.2 Core & Security (`app/modules/core/router.py`, prefix `/api/v1/core`) — 20 routes
Always mounted:
- `GET /settings/public` (unauthenticated white-label branding)
- `GET /settings`, `PUT /settings` (`core.settings.read` / `.write`)
- `GET /branches`, `POST /branches` (`core.org.read` / `.write`)
- `GET /locations`, `POST /locations` (`core.org.read` / `.write`)
- `GET /permissions`, `GET /roles`, `POST /roles`, `PUT /roles/{role_id}/permissions` (`core.rbac.read` / `.write`)
- `GET /users`, `POST /users`, `PATCH /users/{user_id}` (`core.users.read` / `.write`)
- `PUT /users/{user_id}/roles`, `PUT /users/{user_id}/locations`, `PUT /users/{user_id}/approval-levels` (`core.users.write`)
- `GET /sequences`, `POST /sequences/{doc_type}/allocate` (`core.settings.read` / `core.sequences.allocate`)
- `GET /audit-logs` (`core.audit.read`)

### 1.3 Pharmacy & Inventory (`app/modules/pharmacy/router.py`, prefix `/api/v1/pharmacy`) — 19 routes
Mounted in both `his` and `pharmacy` modes:
- Catalog: `GET/POST /categories`, `POST /dosage-forms`, `GET/POST /items`, `GET /batches`, `GET /alerts/expiring`
- Procurement & Stock: `GET/POST /suppliers`, `POST /purchase-orders`, `POST /purchase-orders/{po_id}/approve`, `POST /grns`, `POST /gdns`, `POST /transfers`, `POST /returns`, `POST /stocktakes`
- POS: `GET/POST /pos/customers`, `POST /pos/sales`

### 1.4 Accountant (`app/modules/accountant/router.py`, prefix `/api/v1/accountant`) — 18 routes
Mounted in both `his` and `pharmacy` modes:
- COA & Journals: `GET/POST /accounts`, `GET /cost-centers`, `GET/POST /journals`, `POST /journals/{journal_id}/reverse`
- Treasury & Cheques: `POST /cashboxes`, `POST /bank-accounts`, `POST /vouchers`, `POST /cheque-books`, `POST /cheques`, `POST /cheques/{cheque_id}/status`
- Fixed Assets: `POST /fixed-asset-categories`, `POST /fixed-assets`, `POST /fixed-assets/{asset_id}/depreciate`
- Statements: `GET /reports/trial-balance`, `GET /reports/income-statement`, `GET /reports/balance-sheet`

### 1.5 HIS Clinical, OT, Insurance & Billing (`app/modules/his/router.py`, prefix `/api/v1/his`) — 45 routes
Mounted **only** when `SAITECH_APP_MODE == "his"`:
- Reception: `GET/POST /patients`, `GET/POST /services`, `GET/POST /bookings`, `POST /bookings/{booking_id}/check-in`
- Physician Desktop: `POST /encounters`, `POST /icd-codes`, `POST /encounters/{encounter_id}/diagnoses`, `POST /encounters/{encounter_id}/orders`, `POST /encounters/{encounter_id}/prescriptions`
- Inpatient & MAR: `POST /wards`, `POST /rooms`, `POST /beds`, `POST /admissions`, `POST /admissions/{admission_id}/transfer-bed`, `POST /admissions/{admission_id}/discharge`, `POST /vitals`, `POST /mar/schedules`, `POST /mar/schedules/{schedule_id}/administer`
- OT & PACU: `POST /ot/theatres`, `POST /ot/surgeries`, `POST /ot/surgeries/{surgery_id}/status`, `POST /ot/surgeries/{surgery_id}/preop-checklist`, `POST /ot/surgeries/{surgery_id}/anesthesia`, `POST /ot/surgeries/{surgery_id}/surgeon-notes`, `POST /ot/surgeries/{surgery_id}/consumables`, `POST /ot/surgeries/{surgery_id}/pacu`
- Toggleable Specialties (8 POST endpoints): `POST /specialties/dialysis`, `ophthalmology`, `endoscopy`, `obgyn-deliveries`, `neonatology`, `cardiology-echo`, `physiotherapy`, `nutrition`
- Insurance, Invoices & Commissions: `POST /insurance/companies`, `POST /insurance/plans`, `POST /insurance/patient-policies`, `POST /insurance/preapprovals`, `POST /insurance/claims/export`, `POST /commissions/rules`, `POST /invoices`, `POST /invoices/{invoice_id}/payments`

### 1.6 LIS & Devices (`app/modules/lis/router.py`, prefix `/api/v1/lis`) — 19 routes
Mounted **only** when `SAITECH_APP_MODE == "his"`:
- Catalog & Orders: `GET/POST /categories`, `GET/POST /specimen-types`, `GET/POST /tests`, `GET/POST /orders`, `POST /samples/status`
- Results & Verification: `GET/POST /orders/{lab_order_id}/results`, `POST /orders/{lab_order_id}/verify`, `GET /orders/{lab_order_id}/report`
- Devices: `GET/POST /analyzers`, `GET/PUT /analyzers/{analyzer_id}/mappings`, `GET /device-messages`, `POST /device-messages/{message_id}/retry`

### 1.7 HR & Payroll (`app/modules/hr/router.py`, prefix `/api/v1/hr`) — 13 routes
Mounted **only** when `SAITECH_APP_MODE == "his"`:
- `POST /departments`, `GET/POST /employees`, `POST /contracts`, `POST /shifts`
- `POST /leaves`, `POST /leaves/{leave_id}/decide`, `POST /missions`, `POST /penalties`, `POST /loans`
- `POST /payroll/runs`, `POST /payroll/runs/{run_id}/post`, `GET /payroll/runs/{run_id}/bank-sheet`

---

## 2. LIS Protocol Parsers (`backend/app/lis_worker/parsers/`)

Registered in `registry.py`:
- `HL7_MLLP` -> `HL7v2Parser` (`ORU^R01`, `OUL^R22`, MLLP framing `\x0b...\x1c\x0d`, builds `ACK^R01` with `MSA|AA` or `MSA|AE`).
- `ASTM_E1394` -> `AstmE1394Parser` (ASTM E1381 STX/ETX/ETB + mod-256 hex checksum validation, `H/P/O/R/L` records, `ACK`/`NAK`).
- `SYSMEX_XP` -> `SysmexXP300Parser` (ASTM fallback, `D1U`/`D2U` fixed-width scaled ints, delimited KV).
- `MINDRAY_BC3000` -> `MindrayBC3000Parser` (HL7 or delimited KV).
- `MINDRAY_BS200` -> `MindrayBS200Parser` (HL7 or delimited KV).
- `ZYBIO_Z3` -> `ZybioZ3Parser` (HL7 or delimited KV).
- `EMD22` -> `EMD22Parser` (CSV `SAMPLE_ID,TEST_CODE,VALUE[,UNIT]` or delimited KV).

---

## 3. Frontend Pages Inventory (`frontend/src/app/`)

Shared infra:
- `src/lib/api.ts`: `apiFetch` with `localStorage` JWT Bearer injection & automatic `/auth/refresh` retry on `401`.
- `src/lib/i18n.tsx`: `I18nProvider` (`ar` RTL default / `en` LTR toggle persisted in `localStorage`).
- `src/lib/hotkeys.ts`: `useHotkeys` hook (`F2`, `F4`, `F8`, `F9`, `F10`).
- `src/components/layout/AppShell.tsx`: Sidebar hiding clinical links in `pharmacy` mode; fetches `/core/settings/public`.
- `src/components/print/PrintTemplates.tsx`: `BarcodeLabel` (50x25mm), `ThermalReceipt80mm`, `LabReportA4`.

| Route | File | Current UI Status | Missing / Needed |
| :--- | :--- | :--- | :--- |
| `/` | `app/page.tsx` | **Working MVP**: Login form + Dashboard summary cards | Force-password-change dialog when `must_change_password=true`, live KPIs |
| `/his/reception` | `app/his/reception/page.tsx` | **Partial**: Register patient, search patients, preview/print barcode label | Booking creation, check-in queue, insurance policy assignment, HIS invoice & payment collection |
| `/his/physician` | `app/his/physician/page.tsx` | **Read-only stub**: Lists `/his/bookings` + enabled specialty badges | Encounter workspace, ICD diagnosis entry, lab/clinical orders, e-prescriptions, 8 specialty forms |
| `/his/inpatient` | `app/his/inpatient/page.tsx` | **Static placeholder**: 3 informational text cards only (no API calls) | Ward/Room/Bed board, admit/transfer/discharge, bed cleaning reset, vitals & MAR chart |
| `/his/ot` | `app/his/ot/page.tsx` | **Static placeholder**: 2 informational text cards only (no API calls) | OT calendar, surgery booking, WHO checklist, anesthesia/surgeon notes, consumables, PACU |
| `/lis` | `app/lis/page.tsx` | **Partial**: Lists orders, opens A4 report, manages analyzer mappings, retries device messages | Lab order creation, sample collect/receive/reject, manual result entry, order verify, create analyzer/test |
| `/pharmacy/pos` | `app/pharmacy/pos/page.tsx` | **Partial**: Item grid, barcode Enter-to-add, cart, cash checkout, 80mm receipt | Customer selector, credit/split/discount mode, quantity +/- & remove buttons, Rx dispensing lookup |
| `/pharmacy/inventory` | `app/pharmacy/inventory/page.tsx` | **Read-only**: Lists batches + expiring alert banner | Item/supplier CRUD, PO create & approve, GRN receiving, GDN, transfer, stocktake, returns |
| `/accountant` | `app/accountant/page.tsx` | **Read-only**: Trial Balance, P&L (with Cost Center filter), Balance Sheet, COA | Account/CostCenter creation, manual journal + reversal, cashbox/bank/vouchers, cheques, fixed assets |
| `/hr` | `app/hr/page.tsx` | **Read-only**: Lists employees only | Employee/contract/department CRUD, leaves, loans, payroll run calculation, GL posting, bank sheet |
| `/admin` | `app/admin/page.tsx` | **Partial**: Edit white-label hospital settings + view sequence counters | Users/Roles/Permissions/Branches/Locations/UserLocations/UserApprovalLevel management & audit log viewer |
