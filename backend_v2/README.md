# Medicine-Check — Modular FastAPI Backend v2 & Unified Database

Clean, modular FastAPI backend (`backend_v2`) combining the datasets and proven modules from `E:\Krishna`, `E:\Raghu`, and `Full Stack Medicine/backend`. Runs staged on **port 8002** while keeping the existing backend on **port 8001** intact.

## Unified Database Reconciliation Summary

- **Sources inspected (read-only)**:
  - `E:\Krishna\backend\app\knowledge_base\sources\indian_medicines_seed.json`: **5** CDSCO/PI annotated records (`medicines` + `medicine_information`)
  - `E:\Raghu\medverify-ai\database\medicines.db` / `Full Stack Medicine\backend\database\medicines.db`: **1,502** curated medicine records
  - `E:\Krishna\indian_medicine_data.csv`: **253,973** Indian medicine catalogue records
- **Unified Database (`backend_v2/data/medicine_check_v2.db`)**:
  - Total source rows processed: **255,480**
  - Final unique medicines: **252,795** (distinct by brand + manufacturer + strength + dosage form)
  - Duplicates skipped (idempotent): **2,685**
  - Conflicting records preserved & flagged (`has_conflict = 1`): **61**
  - Normalized multi-ingredient composition rows (`medicine_compositions`): **364,074**
  - Normalized manufacturers (`manufacturers`): **7,815**
  - Clinical information records (`medicine_information`): **5**

## Architecture

```
backend_v2/
├── app/
│   ├── main.py              # FastAPI app, lifespan DB init, CORS, error handlers
│   ├── config.py            # Environment & path settings
│   ├── database.py          # SQLite WAL connections & schema bootstrap
│   ├── authentication/      # Special Admin Access Key + bcrypt + JWT + rate limiting
│   ├── importers/           # Transactional, idempotent importer & CSV rollback
│   ├── matching/            # Composition parser, normalizer, package & rx matchers
│   ├── ocr/                 # RapidOCR/Tesseract package OCR & handwriting OCR
│   ├── reports/             # Blue-and-white PDF builders + PII redaction
│   ├── repositories/        # MedicineRepository & AdminRepository
│   ├── routes/              # Modular API routers
│   ├── safety/              # Alternative medicine classifier & age/duplicate safety checks
│   ├── schemas/             # Pydantic request/response models
│   └── services/            # Package detection, prescription & health services
├── data/                    # medicine_check_v2.db & pre-import .db.bak backups
├── migrations/              # 001_initial_unified_schema.sql
├── scripts/                 # build_unified_db.py, create_admin.py
└── tests/                   # Isolated pytest test suite
```

## API Endpoints Overview

- `GET /api/health` — Backend v2 + SQLite connectivity & medicine count
- `POST /api/auth/otp/send`, `POST /api/auth/otp/verify`, `POST /api/auth/logout` — `+91` Mobile OTP authentication
- `GET /api/user/profile`, `PUT /api/user/profile`, `GET /api/user/history`, `GET /api/user/reports/{report_id}/download`, `DELETE /api/user/reports/{report_id}`, `DELETE /api/user/history` — Authenticated user profile, report ownership & privacy controls
- `GET /api/medicines/catalogue/search`, `GET /api/medicines/search`, `GET /api/medicines/{med_id}`
- `GET /api/medicines/alternatives` — Composition-exact/possible/not-equivalent classifier + age & duplicate-ingredient warnings
- `POST /api/detection/analyze-package`, `POST /api/detection/analyze`, `POST /api/detection/report-pdf`
- `POST /api/prescription/extract`, `POST /api/prescription/verify-package-single`, `POST /api/prescription/compare-all`, `POST /api/prescription/verify-photos`, `POST /api/prescription/report-pdf`, `POST /api/prescription/report-pdf-multi`
- `POST /api/assistant/chat`
- `POST /api/admin/login`, `POST /api/admin/logout`, `GET /api/admin/dashboard`, `GET /api/admin/db-status`, CRUD `/api/admin/medicines`, `/api/admin/catalogue/*`, `/api/admin/users`, `/api/admin/verifications`, `/api/admin/imports`, `/api/admin/audit-logs`, `/api/admin/system-health`, `/api/admin/settings`

## OTP Provider Setup (Local Dev vs Real SMS Provider)

- **Development testing mode**: When `APP_ENV=development` and `OTP_DEV_MODE=true` in `backend_v2/.env`, `DevConsoleOTPProvider` logs a masked dev message on the backend terminal without returning OTPs in API JSON responses and refuses to run if `APP_ENV=production`.
- **Real SMS Webhook Provider**: Set `APP_ENV=production`, `OTP_DEV_MODE=false`, `SMS_PROVIDER=webhook`, `SMS_WEBHOOK_URL=<your-sms-gateway-url>`, and `SMS_WEBHOOK_TOKEN=<bearer-token>` in `backend_v2/.env`.

## Secure Admin Setup & Key Rotation

Generate/rotate `ADMIN_ACCESS_KEY` (24-byte URL-safe `secrets.token_urlsafe`) and revoke active admin sessions cleanly:
```powershell
cd "C:\Users\krish\OneDrive\Desktop\Full Stack Medicine\backend_v2"
..\backend\.venv\Scripts\python.exe scripts\rotate_keys.py
```
Create/update an admin user:
```powershell
..\backend\.venv\Scripts\python.exe scripts\create_admin.py --username admin
```
Separate Admin Portal routes: `/admin`, `/admin/dashboard`, `/admin/medicines`, `/admin/catalogue`, `/admin/users`, `/admin/activity`, `/admin/imports`, `/admin/audit`, `/admin/health`, `/admin/settings` (invalid routes like `/admin4` return 404).

## Running Locally (Windows — Staged on Port 8002)

1. Rebuild or verify the unified database (idempotent):
```powershell
cd "C:\Users\krish\OneDrive\Desktop\Full Stack Medicine\backend_v2"
..\backend\.venv\Scripts\python.exe scripts\build_unified_db.py
```

2. Start `backend_v2` on **port 8002** (leaving old backend on port `8001` untouched):
```powershell
cd "C:\Users\krish\OneDrive\Desktop\Full Stack Medicine\backend_v2"
..\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8002
```

3. Staged frontend connection (`frontend/.env` uses `VITE_API_URL=http://127.0.0.1:8002`, with `frontend/.env.port8001.bak` preserved).

## Running Isolated Tests

```powershell
cd "C:\Users\krish\OneDrive\Desktop\Full Stack Medicine\backend_v2"
..\backend\.venv\Scripts\python.exe -m pytest tests\ -v
```

## Rollback Procedure

Because the previous backend (`backend/` on port `8001`) and database (`backend/database/medicines.db`) remain intact, and checkpoints exist in `_checkpoints/pre_backend_v2` and `_checkpoints/pre_otp_integration`:
1. Copy `frontend\.env.port8001.bak` back over `frontend\.env` (`VITE_API_URL=http://127.0.0.1:8001`).
2. Stop the `backend_v2` Uvicorn process on port `8002` and continue serving port `8001`.
