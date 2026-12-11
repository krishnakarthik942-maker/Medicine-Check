import io
import os
import re
from difflib import SequenceMatcher
from typing import Tuple, Optional, List, Dict, Any
import cv2
import numpy as np
from PIL import Image, ImageOps
import pytesseract
from app.config import get_settings
from app.schemas.detection import ExtractedFields, FieldEvidence

settings = get_settings()
if settings.TESSERACT_CMD and os.path.exists(settings.TESSERACT_CMD):
    pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
elif os.path.exists(r"C:\Program Files\Tesseract-OCR\tesseract.exe"):
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}


def validate_image_bytes(content: bytes, filename: str, max_size_mb: int = 10) -> Tuple[bool, str]:
    if not content:
        return False, "Uploaded file is empty."
    if len(content) > max_size_mb * 1024 * 1024:
        return False, f"File exceeds maximum allowed size of {max_size_mb} MB."

    ext = ""
    if "." in filename:
        ext = "." + filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, "Unsupported file type. Allowed formats: JPG, JPEG, PNG, WEBP."

    try:
        with Image.open(io.BytesIO(content)) as img:
            img.verify()
    except Exception:
        return False, "Invalid or corrupted image content."

    return True, "OK"


def preprocess_image_for_ocr(content: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(content)) as pil_img:
        pil_img = ImageOps.exif_transpose(pil_img)
        pil_img = pil_img.convert("RGB")
        img_np = np.array(pil_img)

    # Resize if too small or too large
    h, w = img_np.shape[:2]
    if max(h, w) < 400:
        scale = 1000 / max(h, w)
        img_np = cv2.resize(img_np, None, fx=scale, fy=scale, interpolation=cv2.INTER_LANCZOS4)
    elif max(h, w) < 800:
        scale = 1000 / max(h, w)
        img_np = cv2.resize(img_np, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    elif max(h, w) > 1400:
        scale = 1400 / max(h, w)
        img_np = cv2.resize(img_np, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    denoised = cv2.bilateralFilter(enhanced, 5, 50, 50)
    return denoised


def run_ocr(preprocessed_img: np.ndarray, config: str = "") -> Tuple[str, bool]:
    """Run Tesseract OCR if available; return (text, ocr_available)."""
    try:
        text = pytesseract.image_to_string(preprocessed_img, config=config)
        return text.strip(), True
    except pytesseract.TesseractNotFoundError:
        return "", False
    except Exception:
        return "", False


def get_ocr_confidence(preprocessed_img: np.ndarray, config: str = "") -> Optional[float]:
    """Return mean word-level OCR confidence (0-100) if available."""
    try:
        data = pytesseract.image_to_data(
            preprocessed_img, config=config, output_type=pytesseract.Output.DICT
        )
        confs = [float(c) for c in data.get("conf", []) if str(c).lstrip("-").isdigit() and int(c) >= 0]
        return round(sum(confs) / len(confs), 2) if confs else None
    except Exception:
        return None


def _extract_text_regions(preprocessed_img: np.ndarray, max_regions: int = 4) -> List[np.ndarray]:
    """Use OpenCV morphological operations to locate and crop dense text regions."""
    h, w = preprocessed_img.shape[:2]
    grad_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    grad = cv2.morphologyEx(preprocessed_img, cv2.MORPH_GRADIENT, grad_kernel)
    _, bw = cv2.threshold(grad, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    connect_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 5))
    connected = cv2.morphologyEx(bw, cv2.MORPH_CLOSE, connect_kernel)

    contours, _ = cv2.findContours(connected, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for cnt in contours:
        x, y, bw_w, bw_h = cv2.boundingRect(cnt)
        if bw_w >= 40 and bw_h >= 14 and (bw_w * bw_h) < (h * w * 0.85):
            boxes.append((y, x, bw_w, bw_h))

    boxes.sort(key=lambda b: b[0])
    crops: List[np.ndarray] = []
    for y, x, bw_w, bw_h in boxes[:max_regions]:
        pad = 6
        y1, y2 = max(0, y - pad), min(h, y + bw_h + pad)
        x1, x2 = max(0, x - pad), min(w, x + bw_w + pad)
        crop = preprocessed_img[y1:y2, x1:x2]
        upscaled = cv2.resize(crop, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        _, otsu_crop = cv2.threshold(upscaled, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        crops.append(otsu_crop)
    return crops


def run_ocr_with_data(preprocessed_img: np.ndarray, config: str = "") -> Tuple[str, List[Dict[str, Any]], bool]:
    """Run Tesseract image_to_data and group words into lines with confidence and bbox."""
    try:
        data = pytesseract.image_to_data(
            preprocessed_img, config=config, output_type=pytesseract.Output.DICT
        )
    except pytesseract.TesseractNotFoundError:
        return "", [], False
    except Exception:
        return "", [], False

    lines_map: Dict[Tuple[int, int, int], List[Dict[str, Any]]] = {}
    n = len(data.get("text", []))
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        conf_raw = str(data["conf"][i])
        conf = float(conf_raw) if conf_raw.lstrip("-").isdigit() and int(conf_raw) >= 0 else None
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines_map.setdefault(key, []).append({
            "text": word,
            "conf": conf,
            "x": int(data["left"][i]),
            "y": int(data["top"][i]),
            "w": int(data["width"][i]),
            "h": int(data["height"][i]),
        })

    line_records: List[Dict[str, Any]] = []
    text_lines: List[str] = []
    for words in lines_map.values():
        line_text = " ".join(w["text"] for w in words).strip()
        confs = [w["conf"] for w in words if w["conf"] is not None]
        mean_conf = round(sum(confs) / len(confs), 2) if confs else None
        x1 = min(w["x"] for w in words)
        y1 = min(w["y"] for w in words)
        x2 = max(w["x"] + w["w"] for w in words)
        y2 = max(w["y"] + w["h"] for w in words)
        line_records.append({
            "text": line_text,
            "confidence": mean_conf,
            "bbox": [x1, y1, x2 - x1, y2 - y1],
        })
        text_lines.append(line_text)

    return "\n".join(text_lines), line_records, True


_RAPID_OCR_ENGINE = None


def _get_rapid_ocr():
    global _RAPID_OCR_ENGINE
    if _RAPID_OCR_ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _RAPID_OCR_ENGINE = RapidOCR()
        except Exception:
            _RAPID_OCR_ENGINE = False
    return _RAPID_OCR_ENGINE if _RAPID_OCR_ENGINE is not False else None


def run_rapidocr_with_data(img_input) -> Tuple[str, List[Dict[str, Any]], bool]:
    """Run RapidOCR and return (text, line_records, available)."""
    engine = _get_rapid_ocr()
    if engine is None:
        return "", [], False
    try:
        res, _ = engine(img_input)
    except Exception:
        return "", [], False

    line_records: List[Dict[str, Any]] = []
    text_lines: List[str] = []
    for item in res or []:
        box, txt, score = item[0], (item[1] or "").strip(), float(item[2])
        if not txt:
            continue
        xs = [int(p[0]) for p in box]
        ys = [int(p[1]) for p in box]
        x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
        line_records.append({
            "text": txt,
            "confidence": round(score * 100, 2),
            "bbox": [x1, y1, x2 - x1, y2 - y1],
        })
        text_lines.append(txt)
    return "\n".join(text_lines), line_records, True


def run_ocr_multi_psm_with_evidence(content: bytes) -> Tuple[str, List[Dict[str, Any]], bool]:
    """Run multi-PSM and region-crop OCR while preserving line-level confidence and bounding boxes for every pass."""
    preprocessed = preprocess_image_for_ocr(content)
    txt1, lines1, ok1 = run_ocr_with_data(preprocessed, config="--psm 6")
    if ok1 and re.search(
        r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)\b|\b(?:tablet|capsule|syrup|injection|suspension)\b",
        txt1,
        re.IGNORECASE,
    ):
        return txt1, lines1, True

    all_lines: List[Dict[str, Any]] = list(lines1)
    seen = {rec["text"] for rec in all_lines}
    any_ok = ok1

    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    sharpened = cv2.filter2D(preprocessed, -1, kernel)
    thresh = cv2.adaptiveThreshold(
        sharpened, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10
    )

    for img_variant, cfg in [(sharpened, "--psm 11"), (thresh, "--psm 6")]:
        _, recs, ok = run_ocr_with_data(img_variant, config=cfg)
        if ok:
            any_ok = True
        for rec in recs:
            if rec["text"] not in seen:
                seen.add(rec["text"])
                all_lines.append(rec)

    for crop in _extract_text_regions(preprocessed):
        _, recs, ok = run_ocr_with_data(crop, config="--psm 6")
        if ok:
            any_ok = True
        for rec in recs:
            if rec["text"] not in seen:
                seen.add(rec["text"])
                all_lines.append(rec)

    # Complementary RapidOCR pass for reflective/small packaging text
    _, rapid_recs, rapid_ok = run_rapidocr_with_data(preprocessed)
    if rapid_ok:
        any_ok = True
        for rec in rapid_recs:
            if rec["text"] not in seen:
                seen.add(rec["text"])
                all_lines.append(rec)

    combined_text = "\n".join(rec["text"] for rec in all_lines)
    return combined_text, all_lines, any_ok


def run_ocr_multi_psm(content: bytes) -> Tuple[str, bool]:
    """Run OCR across multiple preprocessing & PSM modes for reflective medicine packaging."""
    preprocessed = preprocess_image_for_ocr(content)
    # Sharpen + adaptive threshold variant
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    sharpened = cv2.filter2D(preprocessed, -1, kernel)
    thresh = cv2.adaptiveThreshold(
        sharpened, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10
    )

    texts = []
    any_ok = False
    txt1, ok1 = run_ocr(preprocessed, config="--psm 6")
    if ok1:
        any_ok = True
    if txt1:
        texts.append(txt1)

    # Only skip extra PSM/threshold passes if first pass already captured a strength/unit or dosage form
    has_useful_signal = bool(
        re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)\b|\b(?:tablet|capsule|syrup|injection|suspension)\b", txt1, re.IGNORECASE)
    )
    if not has_useful_signal:
        for img_variant, cfg in [
            (sharpened, "--psm 11"),
            (thresh, "--psm 6"),
        ]:
            txt, ok = run_ocr(img_variant, config=cfg)
            if ok:
                any_ok = True
            if txt:
                texts.append(txt)

        # Region-based OCR crops for small/reflective package labels
        for crop in _extract_text_regions(preprocessed):
            txt, ok = run_ocr(crop, config="--psm 6")
            if ok:
                any_ok = True
            if txt:
                texts.append(txt)

        # Orientation fallback if upright passes yielded very little alphanumeric text
        alnum_count = sum(c.isalnum() for c in "".join(texts))
        if alnum_count < 15:
            for rot in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_180, cv2.ROTATE_90_COUNTERCLOCKWISE):
                txt, ok = run_ocr(cv2.rotate(preprocessed, rot), config="--psm 6")
                if ok:
                    any_ok = True
                if txt:
                    texts.append(txt)

    # Deduplicate lines while preserving order
    seen = set()
    unique_lines = []
    for block in texts:
        for line in block.splitlines():
            clean = line.strip()
            if clean and clean not in seen:
                seen.add(clean)
                unique_lines.append(clean)
    return "\n".join(unique_lines), any_ok


def extract_fields_from_text(
    raw_text: str,
    line_evidence: Optional[List[Dict[str, Any]]] = None,
) -> ExtractedFields:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    joined = "\n".join(lines)

    # Strength e.g. 650 mg, 500mg, 100 mg/ml, 125 mg/5 ml, 10% w/w, 1 g
    strength_match = re.search(
        r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|ml)(?:\s*/\s*\d*\s*ml)?|\d+(?:\.\d+)?\s+g|\d+(?:\.\d+)?\s*%)\b",
        joined,
        re.IGNORECASE,
    )
    strength = strength_match.group(1) if strength_match else None

    # Batch number
    batch_match = re.search(
        r"(?:B\.?\s*No\.?|Batch\s*(?:No\.?)?|Lot\s*(?:No\.?)?)\s*[:\-]?\s*([A-Z0-9\-/]{3,20})",
        joined,
        re.IGNORECASE,
    )
    batch_number = batch_match.group(1) if batch_match else None

    # Mfg date
    mfg_match = re.search(
        r"(?:Mfg\.?\s*(?:Date|Dt\.?)?|MFD)\s*[:\-]?\s*(\d{2}[/\-]\d{2,4}|[A-Za-z]{3,9}\s*\d{2,4})",
        joined,
        re.IGNORECASE,
    )
    mfg_date = mfg_match.group(1) if mfg_match else None

    # Exp date
    exp_match = re.search(
        r"(?:Exp\.?\s*(?:Date|Dt\.?)?|EXP|Expiry|Use\s+Before)\s*[:\-]?\s*(\d{2}[/\-]\d{2,4}|\d{2}[/\-]\d{2}[/\-]\d{2,4}|[A-Za-z]{3,9}\s*\d{2,4})",
        joined,
        re.IGNORECASE,
    )
    exp_date = exp_match.group(1) if exp_match else None

    # Licence number
    lic_match = re.search(
        r"(?:Mfg\.?\s*Lic\.?\s*(?:No\.?)?|Lic\.?\s*No\.?)\s*[:\-]?\s*([A-Z0-9/\-]{4,25})",
        joined,
        re.IGNORECASE,
    )
    licence_number = lic_match.group(1) if lic_match else None

    # Manufacturer (strip trailing address after comma if present)
    mfg_co_match = re.search(
        r"(?:Mfd\.?\s*by|Mfg\.?\s*by|Manufactured\s*(?:&|and)?\s*marketed\s*by|Manufactured\s*by|Marketed\s*by)\s*[:\-]?\s*([^\n]{3,80})",
        joined,
        re.IGNORECASE,
    )
    manufacturer = mfg_co_match.group(1).split(",")[0].strip() if mfg_co_match else None

    generic_match = re.search(
        r"\b(Paracetamol|Acetaminophen|Telmisartan|Metformin(?:\s+Hydrochloride)?|Ibuprofen|Amoxicillin|Azithromycin)\b",
        joined,
        re.IGNORECASE,
    )
    generic_name = generic_match.group(1) if generic_match else None
    if not generic_name:
        known_generics = [
            "Paracetamol",
            "Acetaminophen",
            "Telmisartan",
            "Metformin",
            "Ibuprofen",
            "Amoxicillin",
            "Azithromycin",
        ]
        for token in re.findall(r"[A-Za-z]{7,}", joined):
            for known in known_generics:
                if SequenceMatcher(None, token.lower(), known.lower()).ratio() >= 0.85:
                    generic_name = known
                    break
            if generic_name:
                break

    # Brand heuristics: exclude lines that are generic/dosage-form phrases or noisy gibberish
    dosage_or_generic_phrase = re.compile(
        r"\b(?:tablets?|capsules?|syrup|injection|fast\s+release|extended\s+release|sustained\s+release)\b",
        re.IGNORECASE,
    )
    line_conf_map = {
        rec["text"]: rec for rec in (line_evidence or []) if rec.get("text")
    }

    brand_name = None
    for line in lines:
        short_caps = sum(1 for w in line.split() if w.isupper() and len(w) <= 5)
        alpha_ratio = sum(1 for c in line if c.isalnum() or c.isspace()) / max(len(line), 1)
        is_generic_line = bool(generic_name and generic_name.lower() in line.lower())
        rec = line_conf_map.get(line)
        missing_evidence = line_evidence is not None and rec is None
        low_conf = bool(rec and rec.get("confidence") is not None and rec["confidence"] < 50.0)
        if (
            len(line) >= 4
            and line[0].isupper()
            and alpha_ratio >= 0.85
            and not missing_evidence
            and not low_conf
            and re.fullmatch(r"[A-Za-z0-9\s\-\.\/]+", line)
            and not re.search(r"[a-z][A-Z]{2,}", line)
            and re.search(r"[A-Za-z]{3,}", line)
            and not re.match(r"^[^A-Za-z0-9]", line)
            and not re.match(r"^(?:[a-z]|\d+)\s+", line)
            and not re.search(r"\s+[a-z]$", line)
            and short_caps < 3
            and not dosage_or_generic_phrase.search(line)
            and not is_generic_line
        ):
            brand_name = line
            break

    def _ev(
        val: Optional[str],
        missing_reason: str = "Not readable in OCR output",
        min_conf: float = 0.0,
    ) -> FieldEvidence:
        if val:
            matches = [
                rec for rec in (line_evidence or []) if val.lower() in rec["text"].lower()
            ]
            matched_rec = (
                max(matches, key=lambda r: r.get("confidence") if r.get("confidence") is not None else -1.0)
                if matches
                else None
            )
            conf = matched_rec["confidence"] if matched_rec else None
            if conf is not None and conf < min_conf:
                return FieldEvidence(
                    value=val,
                    confidence=conf,
                    source_text=matched_rec["text"],
                    bbox=matched_rec["bbox"],
                    source_view=matched_rec.get("source_view"),
                    status="UNCERTAIN",
                    reason=f"Low OCR confidence ({conf}%)",
                )
            return FieldEvidence(
                value=val,
                confidence=conf,
                source_text=matched_rec["text"] if matched_rec else val,
                bbox=matched_rec["bbox"] if matched_rec else None,
                source_view=matched_rec.get("source_view") if matched_rec else None,
                status="EXTRACTED",
            )
        return FieldEvidence(value=None, confidence=None, source_text=None, bbox=None, status="NOT_DETECTED", reason=missing_reason)

    field_evidence = {
        "brand_name": _ev(brand_name, min_conf=50.0),
        "generic_name": _ev(generic_name, min_conf=40.0),
        "strength": _ev(strength, min_conf=40.0),
        "manufacturer": _ev(manufacturer, min_conf=40.0),
        "batch_number": _ev(batch_number, min_conf=40.0),
        "mfg_date": _ev(mfg_date, min_conf=40.0),
        "exp_date": _ev(exp_date, min_conf=40.0),
    }

    return ExtractedFields(
        brand_name=brand_name,
        generic_name=generic_name,
        active_ingredients=f"{generic_name} {strength}".strip() if generic_name and strength else generic_name,
        strength=strength,
        manufacturer=manufacturer,
        batch_number=batch_number,
        mfg_date=mfg_date,
        exp_date=exp_date,
        licence_number=licence_number,
        raw_text=raw_text,
        field_evidence=field_evidence,
    )