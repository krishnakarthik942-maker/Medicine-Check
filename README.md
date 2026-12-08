# MEDICINE-CHECK

**AI-Assisted Fake Drug Detection & Medicine Information Platform**

MEDICINE-CHECK is an accessible, production-oriented web application designed to help ordinary people—especially elderly users in India—screen medicine packaging for suspicious indicators and look up structured medicine information.

> **Important Medical Disclaimer:** MEDICINE-CHECK is an informational and package-screening aid. A database match or photograph analysis never conclusively proves that a physical medicine is genuine. Always consult a qualified doctor, pharmacist, or national drug regulatory authority (such as CDSCO) before taking or discontinuing any medication.

---

## Technology Stack

- **Frontend:** React.js, Vite, Tailwind CSS, Lucide React
- **Backend:** Python 3.11, FastAPI, Pydantic, SQLAlchemy ORM
- **Database:** SQLite (local development) / PostgreSQL-ready via `DATABASE_URL`
- **Image Processing & OCR:** OpenCV (`opencv-python-headless`), Pillow, Tesseract (`pytesseract`)
- **Testing:** Pytest, FastAPI TestClient, Vite production build

---

## Project Structure

```
medicine-check/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── models/          # Medicine, ImportHistory, AuditLog
│   │   ├── schemas/         # Pydantic request/response schemas
│   │   ├── routes/          # medicines, detection, assistant, admin
│   │   ├── services/        # medicine, ocr, matching, detection, assistant
│   │   ├── knowledge_base/  # importers & Indian medicine seed JSON
│   │   └── security/        # JWT auth & password hashing
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── components/      # Navbar, Footer, AssistantModal
│   │   ├── context/         # AccessibilityContext (dark/light, A+, contrast, TTS)
│   │   ├── pages/           # Home, Detect, Search, Safety, About, Admin
│   │   ├── services/        # API client
│   │   └── App.jsx
│   └── package.json
├── docker-compose.yml
└── README.md
```

---

## Local Setup & Running

### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Swagger API documentation is available at `http://localhost:8000/docs`.

### 2. Frontend

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

---

## API Endpoints

- `GET /api/health` — Health check
- `GET /api/medicines` — List medicines
- `GET /api/medicines/search?q=...` — Search by brand, generic, ingredient, manufacturer, strength, or form
- `GET /api/medicines/{id}` — Medicine details
- `GET /api/medicines/{id}/sources` — Source & verification status
- `POST /api/detection/analyze` — Upload package image (+ optional `manual_text`) for screening
- `GET /api/detection/{id}/result` — Retrieve detection result
- `POST /api/assistant/chat` — Multilingual assistant (`en`, `hi`, `kn`, `te`)
- `GET /api/assistant/languages` — Supported languages
- `POST /api/admin/login` — Admin JWT login
- `GET /api/admin/db-status` — Database statistics & import history
- `GET /api/admin/medicines` — Admin medicine listing
- `POST /api/admin/import` — Transactional JSON import with duplicate detection & rollback
- `PUT /api/admin/medicines/{id}` — Update record & verification status
- `GET /api/admin/audit-logs` — Audit trail

---

## Detection Methodology & Limitations

1. **Image Validation & Preprocessing:** Validates file type (JPG, JPEG, PNG, WEBP), size, and image integrity; applies EXIF orientation correction, grayscale conversion, CLAHE contrast enhancement, and denoising.
2. **OCR & Field Extraction:** Extracts brand name, generic name, strength, manufacturer, batch number, manufacturing date, and expiry date.
3. **Multi-Field Matching & Risk Categories:**
   - **Category A:** No obvious discrepancy detected.
   - **Category B:** Potentially suspicious packaging.
   - **Category C:** Insufficient information to assess.
   - **Category D:** Expired medicine information detected.
4. **Limitations:**
   - Tesseract OCR requires the `tesseract` binary installed on the host OS; when unavailable, users can provide printed text manually.
   - A photo match cannot detect chemical counterfeiting or tampering inside sealed blister packs.
   - Cloud deployment (Vercel/Render) is configured via environment variables (`VITE_API_URL`, `DATABASE_URL`, `CORS_ORIGINS`, `SECRET_KEY`) and has not been deployed to a live public URL in this local session.
