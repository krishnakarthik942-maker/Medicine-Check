"""Singleton OCR engine manager and functional runtime checks for RapidOCR and Tesseract."""

import os
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

from app.config import TESSERACT_CMD

_RAPID_OCR_INSTANCE: Optional[Any] = None


def get_rapid_ocr() -> Any:
    """Lazily initialize and reuse a single RapidOCR engine across all requests."""
    global _RAPID_OCR_INSTANCE
    if _RAPID_OCR_INSTANCE is None:
        from rapidocr_onnxruntime import RapidOCR

        _RAPID_OCR_INSTANCE = RapidOCR()
    return _RAPID_OCR_INSTANCE


def check_tesseract_operational() -> Dict[str, Any]:
    cmd = os.getenv("TESSERACT_CMD", TESSERACT_CMD)
    if not Path(cmd).exists():
        return {"name": "Tesseract OCR", "status": "Offline", "detail": "Executable not found"}
    try:
        proc = subprocess.run([cmd, "--version"], capture_output=True, text=True, timeout=5)
        ver = (proc.stdout.splitlines()[0] if proc.stdout else "ok") if proc.returncode == 0 else "error"
        return {
            "name": "Tesseract OCR",
            "status": "Operational" if proc.returncode == 0 else "Degraded",
            "detail": ver,
        }
    except Exception as exc:
        return {"name": "Tesseract OCR", "status": "Degraded", "detail": str(exc)}


def check_rapidocr_operational() -> Dict[str, Any]:
    """Run a functional tiny synthetic inference pass instead of checking import alone."""
    try:
        ocr = get_rapid_ocr()
        dummy = np.full((40, 120, 3), 255, dtype=np.uint8)
        ocr(dummy)
        return {"name": "RapidOCR Engine", "status": "Operational", "detail": "ONNX runtime verified"}
    except Exception as exc:
        return {"name": "RapidOCR Engine", "status": "Offline", "detail": str(exc)}
