"""Medicine name normalization, combination synonym resolution, and conservative spelling suggestions."""

import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from rapidfuzz import fuzz, process

from app.matching.composition_parser import (
    CURATED_COMBINATION_SYNONYMS,
    CURATED_GENERIC_SYNONYMS,
    normalize_text_key,
)

KNOWN_GENERIC_VOCAB: List[str] = sorted(
    {
        "Paracetamol",
        "Amoxicillin",
        "Clavulanic acid",
        "Co-amoxiclav",
        "Sulfamethoxazole",
        "Trimethoprim",
        "Cotrimoxazole",
        "Metformin",
        "Telmisartan",
        "Ibuprofen",
        "Azithromycin",
        "Cetirizine",
        "Diclofenac",
        "Empagliflozin",
        "Atorvastatin",
        "Amlodipine",
        "Pantoprazole",
        "Omeprazole",
        "Ciprofloxacin",
        "Levofloxacin",
    }
)


_PHARMACOPEIA_RE = re.compile(
    r"\b(?:I\.?P\.?|B\.?P\.?|U\.?S\.?P\.?|E\.?P\.?|Ph\.?Eur\.?|N\.?F\.?)\b\.?",
    re.IGNORECASE,
)


def _strip_pharmacopeia_and_parens(raw: str) -> str:
    s = re.sub(r"\([^)]*\)", " ", raw or "")
    s = _PHARMACOPEIA_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip(" .,:;()-+")


def normalize_name_text(raw: str) -> str:
    s = _strip_pharmacopeia_and_parens(raw)
    s = re.sub(r"[-_]+", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip(" .,:;()")


def resolve_ingredients_and_synonyms(name_or_ing: str, db_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Resolve combination synonyms, generic synonyms, and brand-to-generic via unified DB + medicine_aliases.
    Provides conservative RapidFuzz spelling suggestions WITHOUT auto-accepting typos as matches.
    """
    raw = (name_or_ing or "").strip()
    if not raw:
        return {
            "normalized_name": "",
            "ingredients": [],
            "source": "Not detected",
            "spelling_suggestion": None,
            "requires_confirmation": False,
        }

    norm = normalize_name_text(raw)
    low = norm.lower()

    for key, combo in CURATED_COMBINATION_SYNONYMS.items():
        if key.replace("-", " ") in low or key in low.replace(" ", ""):
            return {
                "normalized_name": " + ".join(combo),
                "ingredients": list(combo),
                "source": "Curated synonym",
                "spelling_suggestion": None,
                "requires_confirmation": False,
            }

    parts = [p.strip() for p in re.split(r"\s*\+\s*|,", norm) if p.strip()]
    resolved_ings: List[str] = []
    any_unresolved = False
    suggestion: Optional[str] = None

    for part in parts:
        p_clean = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)\b", "", part, flags=re.IGNORECASE)
        p_clean = _strip_pharmacopeia_and_parens(p_clean)
        p_low = p_clean.lower()
        if not p_low:
            continue
        if p_low in CURATED_GENERIC_SYNONYMS:
            resolved_ings.append(CURATED_GENERIC_SYNONYMS[p_low])
            continue

        db_ing: Optional[str] = None
        if db_path and Path(db_path).exists():
            try:
                norm_q = normalize_text_key(p_clean)
                with sqlite3.connect(db_path) as conn:
                    conn.row_factory = sqlite3.Row
                    # Check medicine_aliases first
                    alias_row = conn.execute(
                        "SELECT canonical_name FROM medicine_aliases WHERE normalized_alias = ? LIMIT 1",
                        (norm_q,),
                    ).fetchone()
                    if alias_row:
                        db_ing = alias_row["canonical_name"]
                    else:
                        row = conn.execute(
                            """
                            SELECT generic_name, active_ingredients FROM medicines
                            WHERE normalized_brand = ? OR normalized_brand LIKE ?
                            ORDER BY verified DESC, LENGTH(brand_name) ASC
                            LIMIT 1
                            """,
                            (norm_q, f"{norm_q}%"),
                        ).fetchone()
                        if row:
                            raw_db = (row["generic_name"] or row["active_ingredients"] or "").strip()
                            if raw_db:
                                db_ing = re.sub(
                                    r"\(?\s*\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)\s*\)?",
                                    "",
                                    raw_db,
                                    flags=re.IGNORECASE,
                                ).strip(" +,-")
            except Exception:
                pass

        if db_ing:
            db_ing_clean = _strip_pharmacopeia_and_parens(db_ing)
            for sub in re.split(r"\s*\+\s*|,", db_ing_clean):
                sub_c = _strip_pharmacopeia_and_parens(sub)
                if sub_c:
                    resolved_ings.append(CURATED_GENERIC_SYNONYMS.get(sub_c.lower(), sub_c))
            continue

        any_unresolved = True
        resolved_ings.append(p_clean)
        if len(p_clean) >= 5:
            match = process.extractOne(p_clean, KNOWN_GENERIC_VOCAB, scorer=fuzz.ratio)
            if match and match[1] >= 80 and match[0].lower() != p_low:
                suggestion = match[0]

    return {
        "normalized_name": " + ".join(resolved_ings),
        "ingredients": resolved_ings,
        "source": "Catalogue/Synonym" if not any_unresolved else "OCR/User-input",
        "spelling_suggestion": suggestion,
        "requires_confirmation": bool(suggestion),
    }
