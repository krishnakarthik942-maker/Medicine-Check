"""Shared composition, strength, dosage form, route, release type, and normalization helpers."""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

CURATED_COMBINATION_SYNONYMS: Dict[str, List[str]] = {
    "co-amoxiclav": ["Amoxicillin", "Clavulanic acid"],
    "co amoxiclav": ["Amoxicillin", "Clavulanic acid"],
    "coamoxiclav": ["Amoxicillin", "Clavulanic acid"],
    "amoxyclav": ["Amoxicillin", "Clavulanic acid"],
    "amoxiclav": ["Amoxicillin", "Clavulanic acid"],
    "co-trimoxazole": ["Sulfamethoxazole", "Trimethoprim"],
    "cotrimoxazole": ["Sulfamethoxazole", "Trimethoprim"],
}

CURATED_GENERIC_SYNONYMS: Dict[str, str] = {
    "acetaminophen": "Paracetamol",
    "paracetamol ip": "Paracetamol",
    "paracetamol bp": "Paracetamol",
    "paracetamol": "Paracetamol",
    "clavulanate": "Clavulanic acid",
    "clavulanate potassium": "Clavulanic acid",
    "clavulanic acid": "Clavulanic acid",
    "amoxycillin": "Amoxicillin",
    "amoxicillin": "Amoxicillin",
    "amoxicillin trihydrate": "Amoxicillin",
    "sulfamethoxazole": "Sulfamethoxazole",
    "sulphamethoxazole": "Sulfamethoxazole",
    "trimethoprim": "Trimethoprim",
    "salbutamol": "Salbutamol",
    "albuterol": "Salbutamol",
    "furosemide": "Furosemide",
    "frusemide": "Furosemide",
    "metformin": "Metformin",
    "telmisartan": "Telmisartan",
    "ibuprofen": "Ibuprofen",
    "azithromycin": "Azithromycin",
    "cetirizine": "Cetirizine",
    "diclofenac": "Diclofenac",
}

INGREDIENT_INTENDED_USES: Dict[str, str] = {
    "paracetamol": "Commonly used for fever and mild-to-moderate pain relief.",
    "acetaminophen": "Commonly used for fever and mild-to-moderate pain relief.",
    "telmisartan": "Commonly used for managing high blood pressure (hypertension).",
    "metformin": "Commonly used for managing Type 2 diabetes.",
    "amoxicillin": "Antibiotic used for susceptible bacterial infections as prescribed.",
    "clavulanic acid": "Beta-lactamase inhibitor combined with amoxicillin to protect antibiotic activity.",
}

_FORM_PATTERNS: Sequence[Tuple[str, str]] = (
    ("Eye Drops", r"\beye\s*drops?\b"),
    ("Ear Drops", r"\bear\s*drops?\b"),
    ("Nasal Spray", r"\b(?:nasal|nose)\s*spray\b"),
    ("Inhaler", r"\binhalers?\b|\brespules?\b"),
    ("Injection", r"\binjectables?\b|\binjections?\b|\binfusions?\b"),
    ("Suppository", r"\bsuppositor(?:y|ies)\b"),
    ("Patch", r"\bpatches?\b"),
    ("Tablet", r"\b(?:tablets?|tabs?)\b"),
    ("Capsule", r"\b(?:capsules?|caps?)\b"),
    ("Syrup", r"\bsyrups?\b"),
    ("Suspension", r"\bsuspensions?\b"),
    ("Oral Solution", r"\boral\s+(?:solution|liquid)\b"),
    ("Cream", r"\bcreams?\b"),
    ("Ointment", r"\bointments?\b"),
    ("Gel", r"\bgels?\b"),
    ("Lotion", r"\blotions?\b"),
    ("Powder", r"\bpowders?\b|\bgranules?\b|\bsachets?\b"),
    ("Drops", r"\bdrops?\b"),
    ("Spray", r"\bsprays?\b"),
)

_UNIT_STRENGTH_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|ug|g|ml|iu|%)\b", re.IGNORECASE)
_SLASH_STRENGTH_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:mg|mcg|µg|ug|g|ml|iu|%)?\s*/\s*(\d+(?:\.\d+)?)\s*(mg|mcg|µg|ug|g|ml|iu|%)\b",
    re.IGNORECASE,
)


def normalize_text_key(value: Optional[str]) -> str:
    """Lowercase, strip punctuation/hyphens, collapse whitespace."""
    s = (value or "").strip().lower()
    s = re.sub(r"[-_]+", " ", s)
    s = re.sub(r"[^\w\s+./]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def canonicalize_ingredient(raw_name: str) -> str:
    """Map genuine spelling variants (Acetaminophen/Paracetamol, Amoxycillin/Amoxicillin) to canonical names."""
    cleaned = re.sub(r"\b(?:IP|BP|USP)\b", "", raw_name or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" +,-():;")
    if not cleaned:
        return ""
    low = cleaned.lower()
    return CURATED_GENERIC_SYNONYMS.get(low, cleaned)


def parse_strength_parts(raw: Optional[str]) -> List[Tuple[str, str, str]]:
    """Return list of (value, unit, formatted) extracted from a strength or composition snippet."""
    text = (raw or "").strip()
    if not text:
        return []
    out: List[Tuple[str, str, str]] = []
    cleaned = text
    for sm in _SLASH_STRENGTH_RE.finditer(text):
        u = sm.group(3).lower()
        u = "mcg" if u in ("µg", "ug") else u
        out.append((sm.group(1), u, f"{sm.group(1)} {u}"))
        out.append((sm.group(2), u, f"{sm.group(2)} {u}"))
        cleaned = cleaned.replace(sm.group(0), " ")
    for m in _UNIT_STRENGTH_RE.finditer(cleaned):
        u = m.group(2).lower()
        u = "mcg" if u in ("µg", "ug") else u
        out.append((m.group(1), u, f"{m.group(1)} {u}"))
    return out


def parse_composition_components(
    comp1: Optional[str],
    comp2: Optional[str] = None,
    fallback_strength: Optional[str] = None,
) -> List[Dict[str, str]]:
    """
    Parse one or more active ingredients + individual strengths/units cleanly.
    Supports:
      - 'Amoxycillin (500mg)' + 'Clavulanic Acid (125mg)'
      - 'Amoxicillin + Clavulanic acid 500/125 mg'
      - 'Paracetamol 650 mg'
    """
    parts: List[str] = []
    for raw in (comp1, comp2):
        if raw and raw.strip():
            parts.extend(p.strip() for p in re.split(r"\s*\+\s*|,", raw.strip()) if p.strip())

    components: List[Dict[str, str]] = []
    seen = set()
    for part in parts:
        # Handle combo slash like Co-amoxiclav 500/125mg or individual 'Paracetamol (500mg)'
        slash_vals = _SLASH_STRENGTH_RE.findall(part)
        ing_only = _SLASH_STRENGTH_RE.sub("", part)
        ing_only = re.sub(r"\(?\s*\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ug|g|ml|iu|%)\s*\)?", "", ing_only, flags=re.IGNORECASE)
        ing_only = re.sub(r"\s*\+\s*", " ", ing_only).strip(" +,-()")

        low_ing = normalize_text_key(ing_only)
        if slash_vals and low_ing in CURATED_COMBINATION_SYNONYMS:
            combo_names = CURATED_COMBINATION_SYNONYMS[low_ing]
            v1, v2, unit = slash_vals[0]
            unit_norm = unit.lower()
            for cname, val in zip(combo_names, (v1, v2)):
                k = f"{cname.lower()}|{val}|{unit_norm}"
                if k not in seen:
                    seen.add(k)
                    components.append({
                        "ingredient_name": cname,
                        "normalized_ingredient": cname.lower(),
                        "strength_value": val,
                        "strength_unit": unit_norm,
                        "strength_text": f"{val} {unit_norm}",
                    })
            continue

        if low_ing in CURATED_COMBINATION_SYNONYMS and not slash_vals:
            for cname in CURATED_COMBINATION_SYNONYMS[low_ing]:
                k = f"{cname.lower()}||"
                if k not in seen:
                    seen.add(k)
                    components.append({
                        "ingredient_name": cname,
                        "normalized_ingredient": cname.lower(),
                        "strength_value": "",
                        "strength_unit": "",
                        "strength_text": "",
                    })
            continue

        canon = canonicalize_ingredient(ing_only)
        if not canon:
            continue
        strengths = parse_strength_parts(part)
        if not strengths and fallback_strength and len(parts) == 1:
            strengths = parse_strength_parts(fallback_strength)
        if strengths:
            val, unit, fmt = strengths[0]
        else:
            val, unit, fmt = "", "", ""
        k = f"{canon.lower()}|{val}|{unit}"
        if k not in seen:
            seen.add(k)
            components.append({
                "ingredient_name": canon,
                "normalized_ingredient": canon.lower(),
                "strength_value": val,
                "strength_unit": unit,
                "strength_text": fmt,
            })

    return components


def derive_dosage_form(name: Optional[str], pack_or_form: Optional[str] = None) -> str:
    combined = f"{pack_or_form or ''} {name or ''}".lower()
    for label, pattern in _FORM_PATTERNS:
        if re.search(pattern, combined, flags=re.IGNORECASE):
            return label
    return (pack_or_form or "").strip().title() if pack_or_form and len(pack_or_form.strip()) <= 24 else ""


def derive_route(dosage_form: Optional[str]) -> str:
    df = (dosage_form or "").lower()
    if df in {"tablet", "capsule", "syrup", "suspension", "oral solution", "powder"}:
        return "Oral"
    if df == "injection":
        return "Parenteral"
    if df in {"cream", "ointment", "gel", "lotion"}:
        return "Topical"
    if "eye" in df:
        return "Ophthalmic"
    if "ear" in df:
        return "Otic"
    if "nasal" in df or df == "inhaler":
        return "Inhalation / Nasal"
    if df == "suppository":
        return "Rectal"
    return ""


def derive_release_type(name: Optional[str], extra: Optional[str] = None) -> str:
    text = f" {name or ''} {extra or ''} ".lower()
    if re.search(r"\b(?:sr|sustained\s*release)\b", text):
        return "Sustained Release (SR)"
    if re.search(r"\b(?:er|xl|xr|extended\s*release)\b", text):
        return "Extended Release (ER)"
    if re.search(r"\b(?:cr|controlled\s*release|mr|modified\s*release|pr)\b", text):
        return "Modified / Controlled Release"
    if re.search(r"\b(?:dt|md|dispersible|mouth\s*dissolving)\b", text):
        return "Dispersible / Fast-Dissolving"
    return "Standard Release"
