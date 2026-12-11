"""Functional system health check service across SQLite, Tesseract, RapidOCR, Handwriting, PDF, and Storage."""

import io
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

from app.config import BACKUPS_DIR, get_db_path
from app.database import get_connection
from app.ocr.engine import check_rapidocr_operational, check_tesseract_operational, get_rapid_ocr
from app.ocr.handwriting_ocr import extract_handwritten_prescription_text
from app.reports.pdf_builder import generate_package_screening_pdf


def run_system_health_checks(db_path: Optional[Path] = None) -> Dict[str, Any]:
    t0 = time.perf_counter()
    target_db = Path(db_path) if db_path else get_db_path()
    checks: List[Dict[str, Any]] = []

    # 1. SQLite Database
    med_count = 0
    try:
        with get_connection(target_db) as conn:
            med_count = int(conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0])
        checks.append({"name": "SQLite Database", "status": "Operational", "detail": f"Connected ({med_count} medicines)"})
    except Exception as exc:
        checks.append({"name": "SQLite Database", "status": "Offline", "detail": str(exc)})

    # 2. Tesseract CLI
    checks.append(check_tesseract_operational())

    # 3. RapidOCR Engine
    checks.append(check_rapidocr_operational())

    # 4. Handwriting OCR pipeline
    try:
        buf = io.BytesIO()
        Image.new("RGB", (80, 40), color="white").save(buf, format="PNG")
        extract_handwritten_prescription_text(buf.getvalue(), get_rapid_ocr())
        checks.append({"name": "Handwriting OCR", "status": "Operational", "detail": "Deskew + CLAHE + Adaptive pipeline ready"})
    except Exception as exc:
        checks.append({"name": "Handwriting OCR", "status": "Degraded", "detail": str(exc)})

    # 5. PDF Report Generator
    try:
        pdf_b = generate_package_screening_pdf({"report_id": "HEALTH-CHK", "extracted_fields": {}, "status": "UNVERIFIED"}, [])
        checks.append({
            "name": "PDF Report Generator",
            "status": "Operational" if pdf_b.startswith(b"%PDF-1.4") else "Degraded",
            "detail": f"Generated {len(pdf_b)}B test PDF",
        })
    except Exception as exc:
        checks.append({"name": "PDF Report Generator", "status": "Offline", "detail": str(exc)})

    # 6. Storage & Backups
    try:
        BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(BACKUPS_DIR)
        free_gb = round(usage.free / (1024 ** 3), 2)
        checks.append({"name": "Storage & Backups", "status": "Operational" if free_gb > 0.5 else "Degraded", "detail": f"{free_gb} GB free"})
    except Exception as exc:
        checks.append({"name": "Storage & Backups", "status": "Degraded", "detail": str(exc)})

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    checks.insert(0, {"name": "FastAPI Backend v2", "status": "Operational", "detail": f"Response time {elapsed_ms} ms"})

    return {
        "checked_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"),
        "response_time_ms": elapsed_ms,
        "catalogue_count": med_count,
        "checks": checks,
    }
