"""Package photograph OCR pipeline supporting JPG, JPEG, PNG, WebP, and AVIF."""

import io
import os
import re
import time
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image

from app.config import TESSERACT_CMD
from app.ocr.engine import get_rapid_ocr

_HAS_KEY_PHARMA_TOKENS = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)\b", re.IGNORECASE)


def decode_image_rgb(file_bytes: bytes) -> Image.Image:
    return Image.open(io.BytesIO(file_bytes)).convert("RGB")


def _run_rapid_text(ocr_engine, img_bgr: np.ndarray) -> Tuple[str, float]:
    res, _ = ocr_engine(img_bgr)
    if not res:
        return "", 0.0
    texts = []
    confs = []
    for item in res:
        if item and len(item) >= 3:
            txt = str(item[1]).strip()
            if txt:
                texts.append(txt)
                confs.append(float(item[2]))
    avg_c = round(sum(confs) / len(confs), 2) if confs else 0.0
    return " ".join(texts).strip(), avg_c


def extract_package_text(file_bytes: bytes, filename: str = "", timeout_seconds: float = 20.0) -> Dict[str, object]:
    """
    Decode image cleanly in Pillow RGB and extract printed package text using RapidOCR + Tesseract fallback.
    Does not stop prematurely on short arbitrary character counts when medicine/strength fields remain absent.
    """
    t0 = time.perf_counter()
    try:
        pil_rgb = decode_image_rgb(file_bytes)
    except Exception:
        return {"text": "", "confidence": 0.0, "engine": "decode_error"}

    best_text = ""
    best_conf = 0.0
    engine_used = "RapidOCR"

    try:
        arr_bgr = cv2.cvtColor(np.array(pil_rgb), cv2.COLOR_RGB2BGR)
        ocr = get_rapid_ocr()
        txt, conf = _run_rapid_text(ocr, arr_bgr)
        best_text, best_conf = txt, conf

        needs_more = (not _HAS_KEY_PHARMA_TOKENS.search(best_text)) or len(best_text) < 40
        if needs_more and (time.perf_counter() - t0) < timeout_seconds:
            h0, w0 = arr_bgr.shape[:2]
            scale = min(2.0, 1800.0 / max(h0, w0, 1)) if max(h0, w0) < 1600 else 1.0
            up = cv2.resize(arr_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) if scale > 1.05 else arr_bgr
            rots = (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_180)
            for rot in rots:
                if (time.perf_counter() - t0) >= timeout_seconds:
                    break
                if rot is None and scale <= 1.05:
                    continue
                cand = up if rot is None else cv2.rotate(up, rot)
                t2, c2 = _run_rapid_text(ocr, cand)
                if len(t2) > len(best_text) or (_HAS_KEY_PHARMA_TOKENS.search(t2) and not _HAS_KEY_PHARMA_TOKENS.search(best_text)):
                    best_text, best_conf = t2, c2
                if _HAS_KEY_PHARMA_TOKENS.search(best_text) and len(best_text) >= 55:
                    break
    except Exception:
        pass

    if ((not _HAS_KEY_PHARMA_TOKENS.search(best_text)) or len(best_text) < 35) and (time.perf_counter() - t0) < timeout_seconds:
        try:
            import pytesseract

            tess_cmd = os.getenv("TESSERACT_CMD", TESSERACT_CMD)
            if Path(tess_cmd).exists():
                pytesseract.pytesseract.tesseract_cmd = tess_cmd
            for psm in (6, 11):
                if (time.perf_counter() - t0) >= timeout_seconds:
                    break
                t_txt = pytesseract.image_to_string(pil_rgb, config=f"--psm {psm}").strip()
                if len(t_txt) > len(best_text):
                    best_text = t_txt
                    best_conf = max(best_conf, 0.55)
                    engine_used = "Tesseract+RapidOCR"
                if _HAS_KEY_PHARMA_TOKENS.search(best_text) and len(best_text) >= 55:
                    break
        except Exception:
            pass

    return {"text": best_text, "confidence": best_conf, "engine": engine_used}


def extract_edge_and_red_crops_text(file_bytes: bytes) -> str:
    """Targeted OCR for red-ink printed stamps, dark/embossed CLAHE regions, and 30% strip edges."""
    chunks: List[str] = []
    try:
        pil_rgb = decode_image_rgb(file_bytes)
        arr_bgr = cv2.cvtColor(np.array(pil_rgb), cv2.COLOR_RGB2BGR)
        ocr = get_rapid_ocr()

        # 1. Isolate red-printed ink (common on blister batch & expiry codes)
        hsv = cv2.cvtColor(arr_bgr, cv2.COLOR_BGR2HSV)
        m1 = cv2.inRange(hsv, np.array([0, 60, 50]), np.array([15, 255, 255]))
        m2 = cv2.inRange(hsv, np.array([165, 60, 50]), np.array([180, 255, 255]))
        red_mask = cv2.bitwise_or(m1, m2)
        if int(np.count_nonzero(red_mask)) > 50:
            red_bw = cv2.bitwise_not(red_mask)
            red_bgr = cv2.cvtColor(red_bw, cv2.COLOR_GRAY2BGR)
            red_up = cv2.resize(red_bgr, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            for rot in (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
                cand = red_up if rot is None else cv2.rotate(red_up, rot)
                res, _ = ocr(cand)
                if res:
                    chunks.append(" ".join(str(r[1]) for r in res if r and len(r) > 1))

        # 2. CLAHE dark/embossed crops on 30% strip borders (use natural orientation per edge to avoid 3x redundant passes)
        w, h = pil_rgb.size
        edge_specs = [
            ((0, 0, w, max(int(h * 0.30), 1)), (None,)),
            ((0, max(int(h * 0.70), 0), w, h), (None,)),
            ((0, 0, max(int(w * 0.30), 1), h), (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE)),
            ((max(int(w * 0.70), 0), 0, w, h), (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE)),
        ]
        for box, rots in edge_specs:
            crop = pil_rgb.crop(box)
            c_bgr = cv2.cvtColor(np.array(crop), cv2.COLOR_RGB2BGR)
            lab = cv2.cvtColor(c_bgr, cv2.COLOR_BGR2LAB)
            l_ch, a_ch, b_ch = cv2.split(lab)
            l_cl = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(l_ch)
            clahe_bgr = cv2.cvtColor(cv2.merge((l_cl, a_ch, b_ch)), cv2.COLOR_LAB2BGR)
            ch0, cw0 = clahe_bgr.shape[:2]
            c_scale = min(2.0, 1400.0 / max(ch0, cw0, 1)) if max(ch0, cw0) < 1100 else 1.0
            up = cv2.resize(clahe_bgr, None, fx=c_scale, fy=c_scale, interpolation=cv2.INTER_CUBIC) if c_scale > 1.05 else clahe_bgr
            for rot in rots:
                cand = up if rot is None else cv2.rotate(up, rot)
                res, _ = ocr(cand)
                if res:
                    chunks.append(" ".join(str(r[1]) for r in res if r and len(r) > 1))
    except Exception:
        pass
    return " ".join(chunks).strip()
