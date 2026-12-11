"""Package detail extraction (Identity, Multi-Strength Composition, Batch, Mfg, Exp) and expiry validation."""

import calendar
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.matching.medicine_normalizer import resolve_ingredients_and_synonyms

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_DATE_BODY = (
    r"(?:"
    r"\d{1,2}\s*[/\-\.]\s*\d{1,2}\s*[/\-\.]\s*\d{2,4}"
    r"|"
    r"\d{1,2}\s*[/\-\.]\s*\d{2,4}"
    r"|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s\-\./]*\d{2,4}"
    r")"
)

_STANDALONE_DATE_REGEX = re.compile(
    r"\b((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s\-\./']*\d{1,4}|\d{1,2}[/\-\.]\d{2,4})\b",
    re.IGNORECASE,
)
_UNLABELLED_BATCH_NEAR_DATE = re.compile(r"\b([A-Z]{1,3}\d{4,8})\b")

BATCH_REGEX = re.compile(
    r"(?<![a-z])(?:batch\s*no\.?|b\.?\s*no\.?|batch|lot\s*no\.?|lot)\s*[:\-\.#]?\s*([A-Z0-9][A-Z0-9\-\/]{2,18})",
    re.IGNORECASE,
)

MFG_REGEX = re.compile(
    r"(?<![a-z])(?:mfg\.?\s*date|mfg\.?\s*dt\.?|manufacturing\s*date|mfd\.?|mfg\.?)\s*[:\-\.]?\s*(" + _DATE_BODY + r")",
    re.IGNORECASE,
)

EXP_REGEX = re.compile(
    r"(?<![a-z])(?:exp\.?\s*date|exp\.?\s*dt\.?|expiry\s*date|expiry|use\s*before|use\s*by|best\s*before|exp\.?)\s*[:\-\.]?\s*(" + _DATE_BODY + r")",
    re.IGNORECASE,
)

LICENCE_CONTEXT_REGEX = re.compile(r"(?:lic(?:ence|ense)?|mfg\.?\s*lic|regd)", re.IGNORECASE)
LICENCE_VALUE_REGEX = re.compile(r"^[ML]/\d+", re.IGNORECASE)

STRENGTH_TOKEN_REGEX = re.compile(r"(\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%))", re.IGNORECASE)
SLASH_COMBO_STRENGTH_REGEX = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:mg|mcg|µg|g|ml|iu|%)?\s*/\s*(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|ml|iu|%)\b",
    re.IGNORECASE,
)
INGREDIENT_PAIR_REGEX = re.compile(
    r"([A-Za-z]{4,}(?:\s+[A-Za-z]{3,}){0,1}?)\s*(?:IP|BP|USP)?\s*[:\-]?\s*(\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%))",
    re.IGNORECASE,
)
MANUFACTURER_REGEX = re.compile(
    r"\b((?:PT\.?\s+[A-Z][A-Za-z0-9\s\.\-&]{2,40}|[A-Z][A-Za-z0-9\s\.\-&]{2,40}?\s+(?:LIMITED|LTD\.?|PVT\.?\s*LTD\.?|PHARMA(?:CEUTICALS)?|LABS|LABORATORIES|TM)|SANDOZ|GSK|CIPLA|SUN\s+PHARMA|MICRO\s+LABS|GLENMARK|NOVARTIS))\b",
    re.IGNORECASE,
)


def _fmt_strength(raw: str) -> str:
    s = re.sub(r"\s+", " ", raw).strip()
    return re.sub(r"(\d)\s*(mg|mcg|µg|g|ml|iu|%)", r"\1 \2", s, flags=re.IGNORECASE)


def _is_plausible_pharma_strength(raw: str) -> bool:
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|ml|iu|%)", raw or "", re.IGNORECASE)
    if not m:
        return False
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "ml" and val > 2000:
        return False
    if unit in ("mg", "mcg", "µg") and val > 5000:
        return False
    if unit == "g" and val > 500:
        return False
    return True


def extract_all_strengths_from_text(text: str) -> List[str]:
    """Extract all individual strengths including slash formats like 500/125mg or 500mg/125mg."""
    if not text:
        return []
    strengths: List[str] = []
    # Check slash-separated combo strengths first so 500/125mg yields ['500 mg', '125 mg']
    cleaned_for_single = text
    for sm in SLASH_COMBO_STRENGTH_REGEX.finditer(text):
        s1 = _fmt_strength(f"{sm.group(1)} {sm.group(3)}")
        s2 = _fmt_strength(f"{sm.group(2)} {sm.group(3)}")
        if _is_plausible_pharma_strength(s1) and _is_plausible_pharma_strength(s2):
            strengths.extend([s1, s2])
        cleaned_for_single = cleaned_for_single.replace(sm.group(0), " ")
    for m in STRENGTH_TOKEN_REGEX.findall(cleaned_for_single):
        fmt = _fmt_strength(m)
        if _is_plausible_pharma_strength(fmt):
            strengths.append(fmt)
    return list(dict.fromkeys(strengths))


def split_composition_and_strengths(composition: str) -> Tuple[str, str]:
    """Extract all generic ingredient names and all individual strengths (e.g. '800 mg + 160 mg')."""
    text = (composition or "").strip()
    if not text:
        return "", ""
    strengths = extract_all_strengths_from_text(text)
    strength_str = " + ".join(strengths)
    generic = re.sub(r"\(?\s*\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?\s*(?:mg|mcg|µg|g|ml|iu|%)\s*\)?", "", text, flags=re.IGNORECASE)
    generic = re.sub(r"\s*\+\s*", " + ", generic).strip(" +,-")
    return generic, strength_str


def extract_ocr_medicine_identity(text: str, db_path: Optional[Path] = None) -> Dict[str, Any]:
    """Extract brand/generic, multi-ingredient composition, combined strength, dosage form, and manufacturer from OCR text."""
    out: Dict[str, Any] = {
        "brand_name": "",
        "generic_name": "",
        "active_ingredients": "",
        "strength": "",
        "dosage_form": "",
        "manufacturer": "",
        "composition_source": "",
    }
    if not text:
        return out

    # 1. Ingredient + strength pairs (preserve all ingredients & strengths!)
    pairs: List[Tuple[str, str]] = []
    seen_ing = set()
    stop_words = {"each", "tablet", "tablets", "caplet", "caplets", "capsule", "contains", "uncoated", "coated"}
    for m in INGREDIENT_PAIR_REGEX.finditer(text):
        ing_raw = " ".join(w for w in m.group(1).split() if w.lower() not in stop_words).strip()
        ing_raw = re.sub(r"(?:IP|BP|USP)$", "", ing_raw).strip()
        strength_raw = _fmt_strength(m.group(2))
        if len(ing_raw) < 4 or not _is_plausible_pharma_strength(strength_raw):
            continue
        if ing_raw.lower() in ("india", "sikkim", "bengaluru", "mumbai", "hyderabad", "marketed", "manufactured", "road", "dist"):
            continue
        key = f"{ing_raw.lower()}|{strength_raw.lower()}"
        if key not in seen_ing:
            seen_ing.add(key)
            pairs.append((ing_raw, strength_raw))

    all_slash_strengths = extract_all_strengths_from_text(text)

    # 2. Check known combination names (Co-amoxiclav, Cotrimoxazole) or brand+num (Dolo-650)
    m_coamox = re.search(r"\b(co[\-\s]?amoxiclav|amoxyclav|amoxiclav)\b", text, re.IGNORECASE)
    m_brand_num = re.search(r"\b([A-Za-z]{3,18}[\-\s]+(?:650|500|400|250|100|80|40|20|10))\b", text)
    if m_coamox:
        out["brand_name"] = m_coamox.group(1).strip()
        resolved = resolve_ingredients_and_synonyms(out["brand_name"], db_path)
        ings = resolved["ingredients"]
        out["generic_name"] = " + ".join(ings)
        out["composition_source"] = resolved["source"]
        if len(all_slash_strengths) == len(ings):
            out["active_ingredients"] = " + ".join(f"{ing} {st}" for ing, st in zip(ings, all_slash_strengths))
            out["strength"] = " + ".join(all_slash_strengths)
        else:
            out["active_ingredients"] = " + ".join(ings)
            out["strength"] = " + ".join(all_slash_strengths)
    elif re.search(r"\bcotrimoxazole\b", text, re.IGNORECASE):
        out["brand_name"] = "Cotrimoxazole"
        resolved = resolve_ingredients_and_synonyms("Cotrimoxazole", db_path)
        out["generic_name"] = resolved["normalized_name"]
        out["composition_source"] = resolved["source"]
    elif m_brand_num and not any(sw in m_brand_num.group(1).lower() for sw in ("mg", "ml", "pack", "new", "lic")):
        out["brand_name"] = m_brand_num.group(1).strip()

    if not out["active_ingredients"]:
        if pairs:
            # Avoid bogus pair like "Co-amoxiclav 125 mg" when slash 500/125mg is present!
            if len(all_slash_strengths) > len(pairs):
                out["strength"] = " + ".join(all_slash_strengths)
            else:
                out["active_ingredients"] = " + ".join(f"{ing} {st}" for ing, st in pairs)
                out["generic_name"] = out["generic_name"] or " + ".join(ing for ing, _ in pairs)
                out["strength"] = " + ".join(st for _, st in pairs)
        elif all_slash_strengths:
            out["strength"] = " + ".join(all_slash_strengths)

    # 3. Dosage form
    m_form = re.search(r"\b(caplets?|tablets?|capsules?|syrup|suspension|injection|cream|ointment|drops)\b", text, re.IGNORECASE)
    if m_form:
        form = m_form.group(1).capitalize()
        if form.endswith("s") and form.lower() not in ("drops",):
            form = form[:-1]
        out["dosage_form"] = form

    # 4. Manufacturer
    for m_mfg in MANUFACTURER_REGEX.finditer(text):
        cand = re.sub(r"\s+", " ", m_mfg.group(1)).strip(" .,-:")
        if len(cand) >= 5 and not any(bad in cand.lower() for bad in ("overdose", "physician", "contains", "tablet")):
            out["manufacturer"] = cand
            break

    return out


def parse_date_string(raw: str) -> Optional[Tuple[date, bool]]:
    """Parse common Indian and international medicine date strings into (date, is_month_only)."""
    if not raw or not raw.strip():
        return None
    s = raw.strip().replace("'", " ")

    # DD/MM/YYYY or DD/MM/YY
    m_dmy = re.fullmatch(r"(\d{1,2})\s*[/\-\.]\s*(\d{1,2})\s*[/\-\.]\s*(\d{2,4})", s)
    if m_dmy:
        day, month, year = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        if year < 100:
            year += 2000
        if not (1 <= month <= 12) or not (1990 <= year <= 2099):
            return None
        max_day = calendar.monthrange(year, month)[1]
        if not (1 <= day <= max_day):
            return None
        return date(year, month, day), False

    # MM/YYYY or MM/YY
    m_my = re.fullmatch(r"(\d{1,2})\s*[/\-\.]\s*(\d{2,4})", s)
    if m_my:
        month, year = int(m_my.group(1)), int(m_my.group(2))
        if year < 100:
            year += 2000
        if not (1 <= month <= 12) or not (1990 <= year <= 2099):
            return None
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, last_day), True

    # MMM YYYY / MMM-YY / JAN 23 / JAN 25
    m_mon = re.fullmatch(
        r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s\-\./]+(\d{2,4})",
        s,
        re.IGNORECASE,
    )
    if m_mon:
        month = MONTH_MAP[m_mon.group(1).lower()]
        year = int(m_mon.group(2))
        if year < 100:
            year += 2000
        if not (1990 <= year <= 2099):
            return None
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, last_day), True

    return None


def extract_package_fields_from_text(text: str) -> Dict[str, Any]:
    """Conservatively extract labelled batch/mfg/exp and surface unlabelled dates for confirmation."""
    result: Dict[str, Any] = {
        "batch_number": "",
        "mfg_date": "",
        "exp_date": "",
        "unlabelled_dates": [],
    }
    if not text:
        return result

    # 1. Labelled Batch number (skip Mfg. Lic. No.)
    for m in BATCH_REGEX.finditer(text):
        prefix_ctx = text[max(0, m.start() - 12): m.start()]
        cand = m.group(1).strip(" .:-")
        if LICENCE_CONTEXT_REGEX.search(prefix_ctx) or LICENCE_VALUE_REGEX.search(cand):
            continue
        if re.fullmatch(r"\d{1,2}[/\-]\d{2,4}", cand) or cand.lower() in {"date", "no", "number"}:
            continue
        if len(cand) >= 3 and any(ch.isdigit() for ch in cand):
            result["batch_number"] = cand
            break

    # 2. Labelled Manufacturing date
    for m in MFG_REGEX.finditer(text):
        after_label = text[m.start(): m.start() + 15]
        if "lic" in after_label.lower():
            continue
        val = re.sub(r"\s+", " ", m.group(1)).strip(" .:-")
        if val:
            result["mfg_date"] = val
            break

    # 3. Labelled Expiry date
    for m in EXP_REGEX.finditer(text):
        val = re.sub(r"\s+", " ", m.group(1)).strip(" .:-")
        if val:
            result["exp_date"] = val
            break

    # 4. Collect unlabelled dates (e.g. "JAN 23", "JAN 25") WITHOUT auto-assigning Mfg vs Exp
    if not result["mfg_date"] or not result["exp_date"]:
        seen_raw: List[str] = []
        date_positions: List[int] = []
        for dm in _STANDALONE_DATE_REGEX.finditer(text):
            raw_d = re.sub(r"\s+", " ", dm.group(1)).strip()
            parsed = parse_date_string(raw_d)
            if parsed is not None:
                dt, _ = parsed
                if 2015 <= dt.year <= 2040 and raw_d not in seen_raw:
                    seen_raw.append(raw_d)
                    date_positions.append(dm.start())
            elif re.match(r"^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\d{1,2}$", raw_d, re.IGNORECASE):
                # Partial stamped date token like JAN5 -> still surface for user confirmation
                if raw_d not in seen_raw:
                    seen_raw.append(raw_d)
                    date_positions.append(dm.start())
        result["unlabelled_dates"] = seen_raw

        # Conservative unlabelled batch extraction ONLY when adjacent to a stamped date (e.g. A30129 JAN23)
        if not result["batch_number"] and date_positions:
            for bm in _UNLABELLED_BATCH_NEAR_DATE.finditer(text):
                b_cand = bm.group(1)
                if re.match(r"^(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)", b_cand, re.IGNORECASE):
                    continue
                if any(abs(bm.start() - dp) <= 40 for dp in date_positions):
                    result["batch_number"] = b_cand
                    break

    return result


def validate_dates(mfg_raw: str, exp_raw: str, today: Optional[date] = None) -> Dict[str, Any]:
    """Validate expiry and manufacturing dates against current date."""
    if today is None:
        today = datetime.now(timezone.utc).date()

    warnings: List[str] = []
    if not exp_raw:
        if mfg_raw and parse_date_string(mfg_raw) is None:
            warnings.append(f"Manufacturing date '{mfg_raw}' could not be parsed as a valid date.")
        return {
            "expiry_status": "EXPIRY UNVERIFIED",
            "expiry_note": "Expiry date could not be read from the uploaded image(s).",
            "warnings": warnings,
        }

    parsed_exp = parse_date_string(exp_raw)
    if parsed_exp is None:
        warnings.append(f"Expiry date '{exp_raw}' is invalid or unparseable.")
        return {
            "expiry_status": "EXPIRY UNVERIFIED",
            "expiry_note": "Expiry date format is invalid or unreadable.",
            "warnings": warnings,
        }

    exp_dt, is_month_only = parsed_exp

    if mfg_raw:
        parsed_mfg = parse_date_string(mfg_raw)
        if parsed_mfg is None:
            warnings.append(f"Manufacturing date '{mfg_raw}' is invalid or unparseable.")
        else:
            mfg_dt, _ = parsed_mfg
            if mfg_dt > exp_dt:
                warnings.append(
                    f"Manufacturing date ({mfg_raw}) is later than expiry date ({exp_raw})."
                )
                return {
                    "expiry_status": "EXPIRY UNVERIFIED",
                    "expiry_note": "Flagged: manufacturing date is later than expiry date.",
                    "warnings": warnings,
                }

    if exp_dt < today:
        return {
            "expiry_status": "EXPIRED",
            "expiry_note": (
                f"Expired as of {exp_dt.strftime('%b %Y') if is_month_only else exp_dt.isoformat()}. "
                "Do not consume expired medication."
            ),
            "warnings": warnings,
        }

    return {
        "expiry_status": "NOT EXPIRED",
        "expiry_note": (
            f"Valid through {exp_dt.strftime('%B %Y') if is_month_only else exp_dt.isoformat()}. "
            "Note: Not being expired does not alone prove medicine safety or authenticity."
        ),
        "warnings": warnings,
    }


def merge_view_fields(per_view_fields: List[Tuple[str, Dict[str, Any]]]) -> Tuple[Dict[str, Any], Dict[str, str], List[str]]:
    """Merge extracted fields across front/back/side views and detect conflicts."""
    merged: Dict[str, Any] = {"batch_number": "", "mfg_date": "", "exp_date": "", "unlabelled_dates": []}
    sources: Dict[str, str] = {}
    conflicts: List[str] = []

    for view_name, fields in per_view_fields:
        for d in fields.get("unlabelled_dates") or []:
            if d not in merged["unlabelled_dates"]:
                merged["unlabelled_dates"].append(d)
        for key in ("batch_number", "mfg_date", "exp_date"):
            val = (fields.get(key) or "").strip()
            if not val:
                continue
            if not merged[key]:
                merged[key] = val
                sources[key] = f"OCR-extracted ({view_name})"
            elif merged[key].lower() != val.lower():
                conflicts.append(
                    f"Conflicting {key.replace('_', ' ')}: '{merged[key]}' ({sources[key]}) vs '{val}' ({view_name})"
                )

    return merged, sources, conflicts
