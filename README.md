# Saitech HIS — Healthcare ERP, LIS Middleware, Accountant & Saitech Pharmacy

Modern white-label Hospital Information System & Healthcare ERP Suite built with a **FastAPI Modular Monolith**, **PostgreSQL 16 (6 strict FK-enforced schemas)**, an async **TCP/Serial Lab Device Listener Worker**, and a bilingual **Next.js RTL Arabic / LTR English** frontend.

## Quick Start (Docker Compose)

1. Copy environment template and set strong secrets:
   ```bash
   cp .env.example .env
   ```
2. Launch the full **Saitech HIS** suite (PostgreSQL, Redis, FastAPI Backend, LIS Device Worker on ports `5100-5110`, and Next.js Frontend on port `3000`):
   ```bash
   docker compose --profile full up --build -d
   ```
   Or launch **Standalone Saitech Pharmacy** mode:
   ```bash
   SAITECH_APP_MODE=pharmacy docker compose up --build -d postgres redis backend frontend
   ```
3. Initialize a completely blank hospital (zero old patients/transactions, all document sequences reset to `1`):
   ```bash
   docker compose exec backend python -m app.seeds.clean_seed --reset --confirm-reset
   ```

## Local Backend Verification

```bash
cd backend
python tests/run_tests.py
```
