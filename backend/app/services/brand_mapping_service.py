import re
from typing import Optional, Dict, Any

# Separate, maintainable Indian brand-to-verified-composition reference.
# Exact brand+strength keys only; never assume all products under a brand share composition.
VERIFIED_INDIAN_BRANDS: Dict[str, Dict[str, Any]] = {
    "dolo 650": {
        "brand_name": "Dolo 650",
        "ingredients": [{"name": "Paracetamol", "strength": "650 mg"}],
        "dosage_form": "Tablet",
        "intended_use": "Commonly used for fever and mild-to-moderate pain relief.",
    },
    "calpol 500": {
        "brand_name": "Calpol 500",
        "ingredients": [{"name": "Paracetamol", "strength": "500 mg"}],
        "dosage_form": "Tablet",
        "intended_use": "Commonly used for fever and mild-to-moderate pain relief.",
    },
    "crocin advance": {
        "brand_name": "Crocin Advance",
        "ingredients": [{"name": "Paracetamol", "strength": "500 mg"}],
        "dosage_form": "Tablet",
        "intended_use": "Commonly used for fever and mild-to-moderate pain relief.",
    },
    "telma 40": {
        "brand_name": "Telma 40",
        "ingredients": [{"name": "Telmisartan", "strength": "40 mg"}],
        "dosage_form": "Tablet",
        "intended_use": "Commonly used for managing high blood pressure (hypertension).",
    },
    "glycomet 500": {
        "brand_name": "Glycomet 500",
        "ingredients": [{"name": "Metformin", "strength": "500 mg"}],
        "dosage_form": "Tablet",
        "intended_use": "Commonly used for managing Type 2 diabetes.",
    },
}

INGREDIENT_INTENDED_USES: Dict[str, str] = {
    "paracetamol": "Commonly used for fever and mild-to-moderate pain relief.",
    "acetaminophen": "Commonly used for fever and mild-to-moderate pain relief.",
    "telmisartan": "Commonly used for managing high blood pressure (hypertension).",
    "metformin": "Commonly used for managing Type 2 diabetes.",
}


def lookup_brand_composition(text: str) -> Optional[Dict[str, Any]]:
    """Match exact verified brand+strength tokens in OCR text (cautious against OCR noise)."""
    if not text:
        return None
    normalized = re.sub(r"[-_]+", " ", text.lower())
    normalized = re.sub(r"\s+", " ", normalized)
    for key, info in VERIFIED_INDIAN_BRANDS.items():
        if key in normalized:
            return info
    return None


def get_intended_use_for_ingredient(ingredient_name: str) -> Optional[str]:
    norm = re.sub(r"\s+", " ", ingredient_name.strip().lower())
    return INGREDIENT_INTENDED_USES.get(norm)
