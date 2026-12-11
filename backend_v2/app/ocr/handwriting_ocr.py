"""Dedicated handwriting-aware prescription OCR + optional PDF image extraction."""

import io
import re
from typing import Any, Dict, List, Tuple

import cv2
import numpy as np
from PIL import Image

from app.ocr.engine import get_rapid_ocr


def _deskew_bgr(img_bgr: np.ndarray) -> np.ndarray:
    try:
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        inv = cv2.bitwise_not(gray)
        _, thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 200:
            return img_bgr
        angle = cv2.minAreaRect(coords)[-1]
        angle = -(90 + angle) if angle < -45 else -angle
        if abs(angle) < 1.0 or abs(angle) > 12.0:
            return img_bgr
        h, w = img_bgr.shape[:2]
        m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
        return cv2.warpAffine(img_bgr, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    except Exception:
        return img_bgr


def _group_boxes_into_lines(res: List[Any], y_tol: float = 18.0) -> Tuple[List[str], float]:
    if not res:
        return [], 0.0
    items = []
    confs = []
    for entry in res:
        if not entry or len(entry) < 3:
            continue
        box, txt, conf = entry[0], str(entry[1]).strip(), float(entry[2])
        if not txt:
            continue
        cy = sum(pt[1] for pt in box) / 4.0
        cx = sum(pt[0] for pt in box) / 4.0
        items.append((cy, cx, txt))
        confs.append(conf)
    if not items:
        return [], 0.0
    items.sort(key=lambda x: x[0])
    lines: List[List[Tuple[float, float, str]]] = []
    for it in items:
        if not lines or abs(it[0] - lines[-1][0][0]) > y_tol:
            lines.append([it])
        else:
            lines[-1].append(it)
    joined = [" ".join(g[2] for g in sorted(grp, key=lambda x: x[1])) for grp in lines]
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    return joined, mean_conf


def extract_pdf_embedded_images_or_text(pdf_bytes: bytes) -> Tuple[List[bytes], str]:
    """Extract embedded JPEG images or optional PyMuPDF page renders if fitz is available."""
    try:
        import fitz  # type: ignore

        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        imgs: List[bytes] = []
        plain = []
        for page in doc:
            txt = page.get_text("text").strip()
            if txt:
                plain.append(txt)
            pix = page.get_pixmap(dpi=200)
            imgs.append(pix.tobytes("png"))
        return imgs, "\n".join(plain).strip()
    except Exception:
        # Pure-Python JPEG stream fallback inside PDF bytes
        embedded: List[bytes] = []
        for m in re.finditer(rb"\xff\xd8\xff.*?\xff\xd9", pdf_bytes, flags=re.DOTALL):
            if len(m.group(0)) > 1000:
                embedded.append(m.group(0))
        return embedded, ""


def extract_handwritten_prescription_text(file_bytes: bytes, ocr_engine: Any = None, filename: str = "") -> Dict[str, Any]:
    """Run deskew, 2.5x upscale, CLAHE contrast enhancement, and adaptive Gaussian thresholding across passes."""
    if ocr_engine is None:
        ocr_engine = get_rapid_ocr()

    # Handle PDF prescription uploads if PDF header detected
    if file_bytes.lstrip().startswith(b"%PDF") or filename.lower().endswith(".pdf"):
        imgs, direct_text = extract_pdf_embedded_images_or_text(file_bytes)
        if direct_text:
            lines = [ln.strip() for ln in direct_text.splitlines() if ln.strip()]
            return {"text": "\n".join(lines), "confidence": 0.9, "lines": lines}
        if imgs:
            file_bytes = imgs[0]
        else:
            return {
                "text": "",
                "confidence": 0.0,
                "lines": [],
                "notice": "PDF prescription rendering requires an image upload or PyMuPDF renderer on this host.",
            }

    try:
        pil_rgb = Image.open(io.BytesIO(file_bytes)).convert("RGB")
    except Exception:
        return {"text": "", "confidence": 0.0, "lines": []}

    raw_bgr = cv2.cvtColor(np.array(pil_rgb), cv2.COLOR_RGB2BGR)
    deskewed = _deskew_bgr(raw_bgr)
    h0, w0 = deskewed.shape[:2]
    scale = min(2.2, 1800.0 / max(h0, w0, 1)) if max(h0, w0) < 1600 else 1.0
    up_bgr = cv2.resize(deskewed, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) if scale > 1.05 else deskewed

    lab = cv2.cvtColor(up_bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    cl = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(l_ch)
    clahe_bgr = cv2.cvtColor(cv2.merge((cl, a_ch, b_ch)), cv2.COLOR_LAB2BGR)

    all_lines: List[str] = []
    seen_norm = set()
    conf_samples: List[float] = []

    def _run_pass(cand: np.ndarray, y_tol: float) -> Tuple[List[str], float]:
        try:
            res, _ = ocr_engine(cand)
            lines, mean_c = _group_boxes_into_lines(res, y_tol=y_tol)
            if mean_c > 0:
                conf_samples.append(mean_c)
            for ln in lines:
                norm = " ".join(ln.lower().split())
                if norm and norm not in seen_norm:
                    seen_norm.add(norm)
                    all_lines.append(ln)
            return lines, mean_c
        except Exception:
            return [], 0.0

    _run_pass(raw_bgr, 16.0)
    joined_so_far = " ".join(all_lines)
    has_med_strength = bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)\b", joined_so_far, re.IGNORECASE))
    if not (has_med_strength and conf_samples and conf_samples[0] >= 0.80 and len(all_lines) >= 2):
        _run_pass(clahe_bgr, 36.0)
        joined_so_far = " ".join(all_lines)
        has_med_strength = bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)\b", joined_so_far, re.IGNORECASE))
        if not (has_med_strength and len(all_lines) >= 2):
            gray_up = cv2.cvtColor(up_bgr, cv2.COLOR_BGR2GRAY)
            adp = cv2.adaptiveThreshold(gray_up, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11)
            adp_bgr = cv2.cvtColor(adp, cv2.COLOR_GRAY2BGR)
            _run_pass(adp_bgr, 36.0)

    avg_conf = round(sum(conf_samples) / len(conf_samples), 2) if conf_samples else 0.0
    return {"text": "\n".join(all_lines).strip(), "confidence": avg_conf, "lines": all_lines}
