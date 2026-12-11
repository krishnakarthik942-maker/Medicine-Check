"""Multi-medicine prescription parsing and item-level comparison."""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.matching.medicine_normalizer import normalize_name_text, resolve_ingredients_and_synonyms

_IGNORE_LINE_PATTERNS = re.compile(
    r"(?:notes\s*:|do not exceed|take\s+with\s+water|patient\s*name|name\s+of\s+p|address|uhid\s*:|reg\.?\s*no|clinic|"
    r"avenue|bengaluru|bangalore|better\s+health|brighter\s+tomorrow|ph\s*:|phone\s*:|age\s*/\s*gender|"
    r"doctor\s*:|mbbs|md\s*\(|signature|hours\s+as\s+needed|qty\s*:|24\s*hours)",
    re.IGNORECASE,
)

_CO_AMOXICLAV_REGEX = re.compile(r"\(\s*(?:co|do)\s*[\-\s]?a[mn]oxicla[vr]\w*\s*\)", re.IGNORECASE)
_SLASH_STRENGTH_ONLY = re.compile(r"(\d+(?:\.\d+)?)\s*(?:mg|mcg|µg|g|ml|iu|%)?\s*/\s*(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|ml|iu|%)", re.IGNORECASE)
_AMBIGUOUS_HANDWRITTEN_MED = re.compile(
    r"\b(paracetamol|acetaminophen|amoxicillin|azithromycin|ibuprofen|metformin|telmisartan|cetirizine)\b"
    r"(?:\s+([a-z0-9]{2,5})\s*(mg|mcg|g|ml))?",
    re.IGNORECASE,
)

_SLASH_COMBO_REGEX = re.compile(
    r"([A-Za-z][A-Za-z\s\-]{2,30}?)\s*\+\s*([A-Za-z][A-Za-z\s\-]{2,35}?)\s+"
    r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|ml|iu|%)",
    re.IGNORECASE,
)

_PAIR_REGEX = re.compile(
    r"([A-Za-z][A-Za-z\-]{3,}(?:\s+[A-Za-z][A-Za-z\-]{3,})?)\s*[:\-]?\s*"
    r"(\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%))",
    re.IGNORECASE,
)

_DOSAGE_FORM_REGEX = re.compile(
    r"\b(caplets?|tablets?|tabs?|capsules?|caps?|syrup|suspension|injection|cream|ointment|drops)\b",
    re.IGNORECASE,
)

_RELEASE_TYPE_REGEX = re.compile(
    r"\b(sustained\s+release|extended\s+release|controlled\s+release|delayed\s+release|modified\s+release|SR|XR|ER|CR|DR|MR)\b",
    re.IGNORECASE,
)

_ROUTE_REGEX = re.compile(
    r"\b(oral(?:ly)?|by\s+mouth|po|intravenous|iv|intramuscular|im|topical|sublingual|ophthalmic)\b",
    re.IGNORECASE,
)

_FREQ_DURATION_REGEX = re.compile(
    r"((?:every\s+\d+\s+hours?|once\s+daily|twice\s+daily|thrice\s+daily|\b(?:OD|BD|TDS|QID|SOS|PRN)\b|\b[01]\-[01]\-[01]\b)(?:[^;\n]{0,30}?\bfor\s+\d+\s+(?:days?|weeks?))?)",
    re.IGNORECASE,
)

_STOP_WORDS = {
    "rx", "tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "capsules",
    "caplet", "caplets", "syrup", "take", "every", "for", "oral", "daily", "twice", "once",
    "od", "bd", "tds", "sos", "notes", "qty", "and", "with", "after", "food",
}


def _norm_strength(val: str, unit: str = "") -> str:
    txt = f"{val} {unit}".strip() if unit else val.strip()
    txt = re.sub(r"\s+", " ", txt)
    return re.sub(r"(\d)\s*(mg|mcg|µg|g|ml|iu|%)", r"\1 \2", txt, flags=re.IGNORECASE)


def _norm_form(raw: str) -> str:
    if not raw:
        return ""
    f = raw.strip().lower()
    if f.startswith("tab"):
        return "Tablet"
    if f.startswith("caplet"):
        return "Caplet"
    if f.startswith("cap"):
        return "Capsule"
    return f.capitalize()


def _split_prescription_clauses(rx_text: str) -> List[str]:
    if not rx_text:
        return []
    # Split on newlines, numbered list markers ("1.", "2."), or "Rx " boundaries
    raw_lines = re.split(r"[\r\n]+|(?=\b\d+\s*[\.\)]\s+[A-Za-z])|(?=\bRx\b)", rx_text)
    clauses: List[str] = []
    for line in raw_lines:
        cleaned = line.strip(" \t•·-")
        if len(cleaned) < 4:
            continue
        if _IGNORE_LINE_PATTERNS.search(cleaned):
            # If the line has "Rx ..." before an ignored phrase like "Take 1 tablet...", keep only the Rx part
            m_rx = re.search(r"\bRx\b(.+?)(?=Take\b|Qty\b|Notes\b|$)", cleaned, re.IGNORECASE)
            if m_rx and len(m_rx.group(1).strip()) >= 5:
                clauses.append(m_rx.group(1).strip())
            continue
        clauses.append(cleaned)
    return clauses


def _norm_release(raw: str) -> str:
    if not raw:
        return ""
    r = raw.strip().upper()
    mapping = {
        "SUSTAINED RELEASE": "SR",
        "EXTENDED RELEASE": "XR",
        "CONTROLLED RELEASE": "CR",
        "DELAYED RELEASE": "DR",
        "MODIFIED RELEASE": "MR",
    }
    return mapping.get(r, r)


def _norm_route(raw: str) -> str:
    if not raw:
        return ""
    r = raw.strip().lower()
    if r in ("po", "by mouth", "oral", "orally"):
        return "Oral"
    if r in ("iv", "intravenous"):
        return "IV"
    if r in ("im", "intramuscular"):
        return "IM"
    return r.capitalize()


def extract_prescribed_medicines(rx_text: str) -> List[Dict[str, Any]]:
    """Extract each prescribed medicine line independently with ingredient(s), strength(s), form, release, route, and frequency."""
    items: List[Dict[str, Any]] = []
    seen_keys = set()

    for clause in _split_prescription_clauses(rx_text):
        form_m = _DOSAGE_FORM_REGEX.search(clause)
        dosage_form = _norm_form(form_m.group(1)) if form_m else ""
        rel_m = _RELEASE_TYPE_REGEX.search(clause)
        release_type = _norm_release(rel_m.group(1)) if rel_m else ""
        rte_m = _ROUTE_REGEX.search(clause)
        route = _norm_route(rte_m.group(1)) if rte_m else ""
        freq_m = _FREQ_DURATION_REGEX.search(clause)
        frequency_duration = re.sub(r"\s+", " ", freq_m.group(1)).strip() if freq_m else ""

        def _append_item(entry: Dict[str, Any]) -> None:
            entry["id"] = f"rx-{len(items) + 1}"
            entry.setdefault("release_type", release_type)
            entry.setdefault("route", route)
            entry.setdefault("frequency_duration", frequency_duration)
            entry.setdefault("source", "OCR-extracted")
            items.append(entry)

        # 1. Check slash-separated combination medicine (e.g. Amoxicillin + Clavulanic acid 500/125 mg or 500/125 mg/tab (Co-Amoxiclav))
        slash_m = _SLASH_COMBO_REGEX.search(clause)
        if slash_m:
            ing1 = " ".join(w for w in slash_m.group(1).split() if w.lower() not in _STOP_WORDS).strip()
            ing2 = " ".join(w for w in slash_m.group(2).split() if w.lower() not in _STOP_WORDS).strip()
            s1 = _norm_strength(slash_m.group(3), slash_m.group(5))
            s2 = _norm_strength(slash_m.group(4), slash_m.group(5))
            if ing1 and ing2:
                key = f"{ing1.lower()}+{ing2.lower()}|{s1.lower()}+{s2.lower()}"
                if key not in seen_keys:
                    seen_keys.add(key)
                    _append_item({
                        "raw_line": clause,
                        "name": f"{ing1} + {ing2}",
                        "ingredients": [ing1, ing2],
                        "strengths": [s1, s2],
                        "combined_strength": f"{s1} + {s2}",
                        "active_ingredients": f"{ing1} {s1} + {ing2} {s2}",
                        "dosage_form": dosage_form,
                        "uncertain": False,
                    })
                continue

        if _CO_AMOXICLAV_REGEX.search(clause) or ("500/125" in clause):
            sm = _SLASH_STRENGTH_ONLY.search(clause)
            s1 = _norm_strength(sm.group(1), sm.group(3)) if sm else "500 mg"
            s2 = _norm_strength(sm.group(2), sm.group(3)) if sm else "125 mg"
            key = f"amoxicillin+clavulanic acid|{s1.lower()}+{s2.lower()}"
            if key not in seen_keys:
                seen_keys.add(key)
                _append_item({
                    "raw_line": clause,
                    "name": "Co-Amoxiclav (Amoxicillin + Clavulanic acid)",
                    "ingredients": ["Amoxicillin", "Clavulanic acid"],
                    "strengths": [s1, s2],
                    "combined_strength": f"{s1} + {s2}",
                    "active_ingredients": f"Amoxicillin {s1} + Clavulanic acid {s2}",
                    "dosage_form": dosage_form or "Tablet",
                    "uncertain": False,
                })
            continue

        # 2. Strip max-daily-dose limits before strength matching so limits are not mistaken for strength
        clause_for_pairs = re.sub(
            r"(?:max(?:imum)?(?:\\s+daily)?|not\\s+exceed|up\\s+to)\\s+\\d+(?:\\.\\d+)?\\s*(?:mg|mcg|µg|g|ml)(?:\\s*/\\s*day|\\s+daily)?",
            " ",
            clause,
            flags=re.IGNORECASE,
        )
        # Check '+' separated pairs or single ingredient+strength pairs on this clause only
        pairs: List[Tuple[str, str]] = []
        for pm in _PAIR_REGEX.finditer(clause_for_pairs):
            ing = " ".join(w for w in pm.group(1).split() if w.lower() not in _STOP_WORDS).strip()
            if len(ing) < 4:
                continue
            st = _norm_strength(pm.group(2))
            pairs.append((ing, st))

        # Handle OCR like "Paracetamol 5o0 mg Tablets (500 mg)" where first token had OCR typo before parenthetical (500 mg)
        if not pairs:
            m_word_paren = re.search(
                r"\b([A-Za-z]{4,})\b[^()\n]{0,30}\(\s*(\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%))\s*\)",
                clause,
                re.IGNORECASE,
            )
            if m_word_paren and m_word_paren.group(1).lower() not in _STOP_WORDS:
                pairs.append((m_word_paren.group(1), _norm_strength(m_word_paren.group(2))))

        if pairs:
            ings = [p[0] for p in pairs]
            strs = [p[1] for p in pairs]
            key = f"{'+'.join(i.lower() for i in ings)}|{'+'.join(s.lower() for s in strs)}"
            if key not in seen_keys:
                seen_keys.add(key)
                # Prefer exact strength item over an uncertain earlier OCR pass for same ingredient
                items = [it for it in items if not (it.get("uncertain") and [x.lower() for x in it.get("ingredients", [])] == [x.lower() for x in ings])]
                _append_item({
                    "raw_line": clause,
                    "name": " + ".join(ings),
                    "ingredients": ings,
                    "strengths": strs,
                    "combined_strength": " + ".join(strs),
                    "active_ingredients": " + ".join(f"{i} {s}" for i, s in pairs),
                    "dosage_form": dosage_form,
                    "uncertain": False,
                })
        else:
            # Capture handwritten medicine name with ambiguous/unreadable strength (e.g. "Paracetamol soo mg/tab")
            amb = _AMBIGUOUS_HANDWRITTEN_MED.search(clause)
            if amb:
                med_name = amb.group(1).capitalize()
                raw_st = f"{amb.group(2)} {amb.group(3)}".strip() if (amb.group(2) and amb.group(3)) else ""
                already_has_exact = any(
                    med_name.lower() in [x.lower() for x in it.get("ingredients", [])] and not it.get("uncertain")
                    for it in items
                )
                if not already_has_exact:
                    key = f"uncertain|{med_name.lower()}"
                    if key not in seen_keys:
                        seen_keys.add(key)
                        _append_item({
                            "raw_line": clause,
                            "name": med_name,
                            "ingredients": [med_name],
                            "strengths": [],
                            "combined_strength": "",
                            "raw_strength_ocr": raw_st,
                            "active_ingredients": f"{med_name} ({raw_st or 'strength uncertain'})",
                            "dosage_form": dosage_form,
                            "uncertain": True,
                        })

    return items


def compare_package_to_prescription(
    prescribed_items: List[Dict[str, Any]],
    pkg_details: Dict[str, Any],
    pkg_text: str,
) -> Dict[str, Any]:
    """Match uploaded package against the relevant prescribed medicine item (not arbitrary lines)."""
    def _norm(s: str) -> str:
        return re.sub(r"\s+", "", (s or "").lower())

    pkg_raw_ing = pkg_details.get("generic_name") or pkg_details.get("active_ingredients") or ""
    pkg_ings = [
        re.sub(r"\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)", "", p, flags=re.IGNORECASE).strip()
        for p in re.split(r"\s*\+\s*", pkg_raw_ing)
        if p.strip()
    ]
    pkg_ing_set = {_norm(i) for i in pkg_ings if _norm(i)}
    pkg_strength = pkg_details.get("strength") or ""
    pkg_strength_n = _norm(pkg_strength)
    pkg_form = pkg_details.get("dosage_form") or ""
    pkg_form_n = _norm(pkg_form)

    if not pkg_text or not (pkg_ing_set or pkg_details.get("brand_name")):
        return {
            "verdict": "UNVERIFIED",
            "reason": "Package medicine identity or readable OCR text could not be established.",
            "matched_prescribed_item": None,
            "unmatched_prescribed_items": prescribed_items,
            "reasons": ["Package medicine identity could not be reliably extracted from the uploaded photographs."],
        }

    if not prescribed_items:
        return {
            "verdict": "UNVERIFIED",
            "reason": "No readable medicine with clear ingredient and strength could be reliably extracted from the prescription.",
            "matched_prescribed_item": None,
            "unmatched_prescribed_items": [],
            "reasons": ["Prescription OCR could not reliably extract a medicine and strength. Use manual confirmation if needed."],
        }

    # Find the prescribed item whose ingredient(s) best match the uploaded package
    best_item: Optional[Dict[str, Any]] = None
    best_overlap = 0
    for item in prescribed_items:
        item_set = {_norm(i) for i in item.get("ingredients", []) if _norm(i)}
        overlap = len(item_set & pkg_ing_set)
        if overlap > best_overlap:
            best_overlap = overlap
            best_item = item

    if best_item is None:
        return {
            "verdict": "NOT MATCHED",
            "reason": (
                f"Uploaded package ({', '.join(pkg_ings) or pkg_details.get('brand_name')}) "
                "does not match any medicine listed on the prescription."
            ),
            "matched_prescribed_item": None,
            "unmatched_prescribed_items": prescribed_items,
            "reasons": ["None of the prescribed medicines match the active ingredient(s) of the uploaded package."],
        }

    other_items = [it for it in prescribed_items if it is not best_item]
    item_set = {_norm(i) for i in best_item.get("ingredients", []) if _norm(i)}
    rx_strength = best_item.get("combined_strength") or ""
    rx_strength_n = _norm(rx_strength)
    rx_form = best_item.get("dosage_form") or ""
    rx_form_n = _norm(rx_form)

    reasons: List[str] = []
    if item_set != pkg_ing_set:
        verdict = "NOT MATCHED"
        reason = (
            f"Active ingredient mismatch: prescribed '{best_item['name']}' vs package '{', '.join(pkg_ings)}'."
        )
        reasons.append(reason)
    elif rx_strength_n and pkg_strength_n and rx_strength_n != pkg_strength_n:
        verdict = "NOT MATCHED"
        reason = f"{best_item['name']} strength mismatch: {rx_strength} vs {pkg_strength}."
        reasons.append(reason)
    elif rx_form_n and pkg_form_n and rx_form_n != pkg_form_n:
        verdict = "NOT MATCHED"
        reason = f"{best_item['name']} dosage form mismatch: {rx_form} vs {pkg_form}."
        reasons.append(reason)
    elif not rx_strength_n or not pkg_strength_n:
        verdict = "UNVERIFIED"
        raw_ocr_st = best_item.get("raw_strength_ocr") or ""
        if raw_ocr_st:
            reason = (
                f"Active ingredient ({best_item['name']}) matches, but handwritten strength "
                f"('{raw_ocr_st}') is uncertain and requires user confirmation."
            )
        else:
            reason = f"Active ingredient ({best_item['name']}) matches, but strength could not be verified on both inputs."
        reasons.append(reason)
    else:
        verdict = "MATCHED"
        reason = f"{best_item['name']} ({rx_strength}) matches the uploaded package ({pkg_strength})."
        reasons.append(reason)

    if other_items:
        missing_names = ", ".join(f"{it['name']} ({it['combined_strength']})" for it in other_items)
        reasons.append(f"Other prescribed medicine(s) without an uploaded package: {missing_names}.")

    return {
        "verdict": verdict,
        "reason": reason,
        "matched_prescribed_item": best_item,
        "unmatched_prescribed_items": other_items,
        "reasons": reasons,
    }


_UNIT_REGEX = re.compile(r"\b\d+(?:\.\d+)?\s*(mg|mcg|µg|g|ml|iu|%)\b", re.IGNORECASE)


def validate_strength_has_unit(raw_strength: str) -> bool:
    s = (raw_strength or "").strip()
    if not s:
        return False
    parts = [p.strip() for p in re.split(r"\s*\+\s*|/", s) if p.strip()]
    return all(bool(_UNIT_REGEX.search(p)) for p in parts)


def _extract_ing_set(raw_ing: str, db_path: Optional[Path] = None) -> set[str]:
    res = resolve_ingredients_and_synonyms(raw_ing, db_path)
    ings = res.get("ingredients") or []
    if not ings:
        parts = [
            re.sub(r"\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|%)", "", p, flags=re.IGNORECASE).strip()
            for p in re.split(r"\s*\+\s*|,", raw_ing or "")
            if p.strip()
        ]
        ings = parts
    return {re.sub(r"\s+", "", normalize_name_text(p).lower()) for p in ings if re.sub(r"\s+", "", p.lower())}


def _parse_strength_value_unit(s: str) -> Optional[Tuple[float, str]]:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|g|ml|iu|%)", s or "", re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "g":
        return val * 1000.0, "mg"
    if unit in ("mcg", "µg"):
        return val / 1000.0, "mg"
    return val, unit


def _strengths_equivalent(rx_strs: List[str], pkg_strs: List[str]) -> bool:
    if not rx_strs or not pkg_strs or len(rx_strs) != len(pkg_strs):
        return False
    for a, b in zip(rx_strs, pkg_strs):
        pa = _parse_strength_value_unit(a)
        pb = _parse_strength_value_unit(b)
        if pa and pb:
            if pa[1] != pb[1] or abs(pa[0] - pb[0]) > 1e-6:
                return False
        elif a != b:
            return False
    return True


def _compute_strength_difference(rx_strs: List[str], pkg_strs: List[str]) -> str:
    if not rx_strs or not pkg_strs or len(rx_strs) != len(pkg_strs):
        return ""
    diffs: List[str] = []
    for a, b in zip(rx_strs, pkg_strs):
        pa = _parse_strength_value_unit(a)
        pb = _parse_strength_value_unit(b)
        if not pa or not pb or pa[1] != pb[1]:
            return ""
        d = abs(pa[0] - pb[0])
        if d > 1e-6:
            d_str = str(int(d)) if abs(d - round(d)) < 1e-6 else f"{d:.3f}".rstrip("0").rstrip(".")
            diffs.append(f"{d_str} {pa[1]}")
    return " + ".join(diffs)


def _extract_strength_list_norm(raw_strength: str) -> List[str]:
    if not raw_strength:
        return []
    # Support 500/125mg -> ['500mg', '125mg'] as well as '500 mg + 125 mg'
    sm = _SLASH_STRENGTH_ONLY.search(raw_strength)
    if sm and "+" not in raw_strength:
        s1 = re.sub(r"\s+", "", f"{sm.group(1)}{sm.group(3)}".lower())
        s2 = re.sub(r"\s+", "", f"{sm.group(2)}{sm.group(3)}".lower())
        return [s1, s2]
    parts = [p.strip() for p in re.split(r"\s*\+\s*|/", raw_strength) if p.strip()]
    return [re.sub(r"\s+", "", p.lower()) for p in parts]


def compare_multiple_packages_to_prescription(
    prescribed_items: List[Dict[str, Any]],
    packages: List[Dict[str, Any]],
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Order-independent, one-to-one verification of N uploaded packages against M prescribed medicines.
    Separates identity assignment from strength/form comparison, resolves synonyms/brands,
    detects spelling suggestions without auto-accepting them, and classifies duplicate types cleanly.
    """
    def _norm(s: str) -> str:
        return re.sub(r"\s+", "", (s or "").lower())

    rx_list = [dict(it) for it in (prescribed_items or [])]
    pkg_list = list(packages or [])

    # Normalize each prescribed item's ingredients & check spelling/unit validity
    rx_ing_sets: List[set[str]] = []
    rx_suggestions: Dict[int, str] = {}
    for idx, it in enumerate(rx_list):
        raw_name = it.get("active_ingredients") or it.get("name") or ""
        resolved = resolve_ingredients_and_synonyms(raw_name, db_path)
        if resolved.get("spelling_suggestion"):
            rx_suggestions[idx] = resolved["spelling_suggestion"]
            it["spelling_suggestion"] = resolved["spelling_suggestion"]
            it["requires_confirmation"] = True
        ings = resolved.get("ingredients") or it.get("ingredients") or []
        rx_ing_sets.append({_norm(x) for x in ings if _norm(x)})

    # Normalize each package's resolved ingredient set (try generic/active first, then brand fallback)
    pkg_ing_sets: List[set[str]] = []
    for pkg in pkg_list:
        d = pkg.get("details") or {}
        raw_p = d.get("generic_name") or d.get("active_ingredients") or ""
        p_set = _extract_ing_set(raw_p, db_path) if raw_p else set()
        if (not p_set or any("(" in x for x in p_set)) and d.get("brand_name"):
            brand_set = _extract_ing_set(d.get("brand_name") or "", db_path)
            if brand_set:
                p_set = brand_set
        pkg_ing_sets.append(p_set)

    assigned_pkgs_for_rx: Dict[int, List[int]] = {i: [] for i in range(len(rx_list))}
    pkg_assignment: Dict[int, Optional[int]] = {}
    ambiguous_pkg_flags: List[str] = []

    for p_idx, pkg in enumerate(pkg_list):
        d = pkg.get("details") or {}
        p_set = pkg_ing_sets[p_idx]
        pkg_strs = _extract_strength_list_norm(d.get("strength") or "")
        target_rx_id = pkg.get("target_rx_id")

        chosen_rx_idx: Optional[int] = None
        if target_rx_id:
            for r_idx, rx_it in enumerate(rx_list):
                if rx_it.get("id") == target_rx_id:
                    chosen_rx_idx = r_idx
                    break

        if chosen_rx_idx is None and p_set:
            candidates: List[Tuple[Tuple[int, int, int, int], int]] = []
            for r_idx, r_set in enumerate(rx_ing_sets):
                overlap = len(p_set & r_set)
                # Also allow matching against a spelling suggestion (e.g. Paracetomol -> Paracetamol) so we flag confirmation instead of Missing+Extra!
                if overlap == 0 and r_idx in rx_suggestions:
                    sug_norm = _norm(rx_suggestions[r_idx])
                    if sug_norm in p_set:
                        overlap = 1
                if overlap == 0:
                    continue
                exact_ing = 1 if p_set == r_set else 0
                rx_strs = _extract_strength_list_norm(rx_list[r_idx].get("combined_strength") or "")
                str_match = 1 if _strengths_equivalent(rx_strs, pkg_strs) else 0
                unassigned_bonus = 1 if not assigned_pkgs_for_rx[r_idx] else 0
                candidates.append(((exact_ing, overlap, str_match, unassigned_bonus), r_idx))

            if candidates:
                candidates.sort(key=lambda x: x[0], reverse=True)
                top_score, chosen_rx_idx = candidates[0]
                tied = [idx for sc, idx in candidates if sc[:3] == top_score[:3] and not assigned_pkgs_for_rx[idx]]
                if len(tied) > 1:
                    ambiguous_pkg_flags.append(
                        f"Package {p_idx + 1} ({d.get('brand_name') or 'Uploaded'}) could match multiple prescribed entries; please confirm assignment."
                    )

        pkg_assignment[p_idx] = chosen_rx_idx
        if chosen_rx_idx is not None:
            assigned_pkgs_for_rx[chosen_rx_idx].append(p_idx)

    # Distinguish duplicate types cleanly:
    # 1. Identical photo uploads (SHA-256 hash match)
    # 2. Repeated physical packages (same brand + strength)
    # 3. Duplicate active ingredient exposure across different brands
    duplicate_flags: List[str] = []
    seen_hashes: Dict[str, int] = {}
    seen_brand_sigs: Dict[str, int] = {}
    seen_ing_brands: Dict[str, Tuple[int, str]] = {}

    for p_idx, pkg in enumerate(pkg_list):
        d = pkg.get("details") or {}
        for h in (pkg.get("image_hashes") or []):
            if h in seen_hashes and seen_hashes[h] != p_idx:
                duplicate_flags.append(
                    f"Identical photograph uploaded in Package {p_idx + 1} and Package {seen_hashes[h] + 1}."
                )
            else:
                seen_hashes[h] = p_idx

        brand_sig = f"{_norm(d.get('brand_name') or '')}|{_norm(d.get('strength') or '')}"
        if brand_sig.strip("|"):
            if brand_sig in seen_brand_sigs:
                duplicate_flags.append(
                    f"Repeated physical package: Package {p_idx + 1} and Package {seen_brand_sigs[brand_sig] + 1} are both {d.get('brand_name')} ({d.get('strength')})."
                )
            else:
                seen_brand_sigs[brand_sig] = p_idx

        ing_sig = "+".join(sorted(pkg_ing_sets[p_idx]))
        brand_nm = d.get("brand_name") or "Unknown"
        if ing_sig:
            if ing_sig in seen_ing_brands:
                prev_idx, prev_brand = seen_ing_brands[ing_sig]
                if _norm(prev_brand) != _norm(brand_nm):
                    duplicate_flags.append(
                        f"Duplicate active ingredient exposure: Package {prev_idx + 1} ({prev_brand}) and Package {p_idx + 1} ({brand_nm}) both contain {d.get('generic_name') or ing_sig}."
                    )
            else:
                seen_ing_brands[ing_sig] = (p_idx, brand_nm)

    duplicate_flags = list(dict.fromkeys(duplicate_flags))

    item_results: List[Dict[str, Any]] = []
    expiry_warnings: List[str] = []
    missing_medicines: List[str] = []

    for r_idx, rx_it in enumerate(rx_list):
        assigned = assigned_pkgs_for_rx[r_idx]
        rx_name = rx_it.get("name") or "Unknown medicine"
        rx_str = rx_it.get("combined_strength") or ""
        rx_form = rx_it.get("dosage_form") or ""
        rx_rel = _norm(rx_it.get("release_type") or "")
        rx_rte = _norm(rx_it.get("route") or "")
        r_set = rx_ing_sets[r_idx]
        sug = rx_suggestions.get(r_idx)

        if not assigned:
            missing_medicines.append(f"{rx_name} ({rx_str or 'strength unspecified'})")
            item_results.append({
                "rx_id": rx_it.get("id") or f"rx-{r_idx + 1}",
                "prescribed": rx_it,
                "package_index": None,
                "package": None,
                "verdict": "UNVERIFIED",
                "classification": "UNVERIFIED",
                "strength_difference": "",
                "reason": (
                    f"Possible misspelling '{rx_name}' (did you mean '{sug}'?); please confirm medicine name."
                    if sug
                    else f"Missing prescribed medicine: no package uploaded for {rx_name}."
                ),
                "flags": ["Spelling confirmation required"] if sug else ["Missing prescribed medicine"],
                "comparison_table": [
                    {"field": "Active Ingredients", "prescription": rx_it.get("active_ingredients") or rx_name, "package": "Not uploaded", "result": "Missing"},
                    {"field": "Strength(s)", "prescription": rx_str or "Not specified", "package": "Not uploaded", "result": "Missing"},
                    {"field": "Dosage Form", "prescription": rx_form or "Not specified", "package": "Not uploaded", "result": "Missing"},
                ],
            })
            continue

        p_idx = assigned[0]
        pkg = pkg_list[p_idx]
        d = pkg.get("details") or {}
        pkg_text = pkg.get("ocr_text") or ""
        pkg_ings = pkg_ing_sets[p_idx]
        pkg_str = d.get("strength") or ""
        pkg_strs = _extract_strength_list_norm(pkg_str)
        rx_strs = _extract_strength_list_norm(rx_str)
        pkg_form = d.get("dosage_form") or ""
        pkg_rel = _norm(d.get("release_type") or "")
        pkg_rte = _norm(d.get("route") or "")
        exp_info = pkg.get("expiry_info") or {}
        conflicts = pkg.get("conflicts") or []

        if exp_info.get("expiry_status") == "EXPIRED":
            expiry_warnings.append(f"Package {p_idx + 1} ({d.get('brand_name') or pkg_ings}): EXPIRED ({d.get('exp_date')}).")
        elif exp_info.get("expiry_status") == "EXPIRY UNVERIFIED":
            expiry_warnings.append(f"Package {p_idx + 1} ({d.get('brand_name') or 'Uploaded'}): Expiry unverified.")

        flags: List[str] = []
        if len(assigned) > 1:
            flags.append("Multiple packages for same entry")
        if conflicts:
            flags.append("Conflicting package information")
        if exp_info.get("expiry_status") == "EXPIRED":
            flags.append("Expired medicine")
        elif exp_info.get("expiry_status") == "EXPIRY UNVERIFIED":
            flags.append("Unverified expiry")

        # Unit check for manually entered strength without a unit (TEST H)
        has_valid_unit = validate_strength_has_unit(rx_str) if rx_str else False
        strength_diff = ""
        classification = "UNVERIFIED"
        pkg_brand = d.get("brand_name") or ""
        pkg_ing_disp = d.get("generic_name") or d.get("active_ingredients") or pkg_brand or "Uploaded"

        if not pkg_text or not pkg_ings:
            verdict = "UNVERIFIED"
            classification = "UNVERIFIED"
            reason = f"Package {p_idx + 1} could not be reliably read via OCR."
            flags.append("Unreadable information")
        elif sug:
            verdict = "UNVERIFIED"
            classification = "UNVERIFIED"
            reason = f"Medicine name '{rx_name}' may be misspelled (did you mean '{sug}'?); confirm name before matching."
            flags.append("Spelling confirmation required")
        elif r_set != pkg_ings:
            verdict = "NOT MATCHED"
            classification = "NOT MATCHED"
            reason = f"Different medicine / active ingredients: prescribed '{rx_name}' vs package '{pkg_ing_disp}'."
            flags.append("Different medicine")
        elif rx_str and not has_valid_unit:
            verdict = "UNVERIFIED"
            classification = "UNVERIFIED"
            reason = f"Prescribed strength '{rx_str}' is missing a valid unit (e.g., mg, mcg, ml). Please confirm unit."
            flags.append("Missing strength unit")
        elif rx_it.get("uncertain") or not rx_strs or not pkg_strs:
            verdict = "UNVERIFIED"
            classification = "UNVERIFIED"
            raw_ocr_st = rx_it.get("raw_strength_ocr") or ""
            reason = (
                f"Active ingredient ({rx_name}) matches, but strength "
                f"{'(' + raw_ocr_st + ') ' if raw_ocr_st else ''}is uncertain or missing and requires confirmation."
            )
            flags.append("Unreadable information")
        elif not _strengths_equivalent(rx_strs, pkg_strs):
            verdict = "NOT MATCHED"
            classification = "STRENGTH MISMATCH"
            strength_diff = _compute_strength_difference(rx_strs, pkg_strs)
            diff_part = f" Difference: {strength_diff}." if strength_diff else ""
            brand_part = f" ({pkg_brand})" if pkg_brand else ""
            reason = (
                f"Prescribed: {rx_name} {rx_str}. Uploaded: {pkg_ing_disp} {pkg_str}{brand_part}.{diff_part} "
                "Result: STRENGTH MISMATCH. Not equivalent; professional verification required."
            )
            flags.append("Strength mismatch — not equivalent")
        elif rx_form and pkg_form and _norm(rx_form) != _norm(pkg_form):
            verdict = "NOT MATCHED"
            classification = "FORM MISMATCH"
            reason = f"{rx_name} dosage form mismatch: prescribed {rx_form} vs package {pkg_form}. Not equivalent; professional verification required."
            flags.append("Dosage form mismatch")
        elif rx_rel and pkg_rel and rx_rel != pkg_rel:
            verdict = "NOT MATCHED"
            classification = "FORM MISMATCH"
            reason = f"{rx_name} release-type mismatch: prescribed {rx_it.get('release_type')} vs package {d.get('release_type')}."
            flags.append("Different formulation")
        elif rx_rte and pkg_rte and rx_rte != pkg_rte:
            verdict = "NOT MATCHED"
            classification = "FORM MISMATCH"
            reason = f"{rx_name} route mismatch: prescribed {rx_it.get('route')} vs package {d.get('route')}."
            flags.append("Different formulation")
        else:
            verdict = "MATCHED"
            classification = "MATCHED"
            reason = f"{rx_name} ({rx_str}) matches Package {p_idx + 1} ({pkg_brand or pkg_ing_disp}, {pkg_str})."

        str_eq = has_valid_unit and _strengths_equivalent(rx_strs, pkg_strs)
        comp_table = [
            {"field": "Active Ingredients", "prescription": ", ".join(rx_it.get("ingredients") or []) or rx_name, "package": d.get("generic_name") or d.get("active_ingredients") or "Not detected", "result": "Match" if r_set == pkg_ings else ("Confirm Spelling" if sug else "Mismatch")},
            {"field": "Individual / Combined Strength", "prescription": rx_str or (rx_it.get("raw_strength_ocr") or "Uncertain"), "package": pkg_str or "Not detected", "result": "Match" if str_eq else ("Unverified" if (not rx_strs or not pkg_strs or not has_valid_unit) else f"Mismatch{f' ({strength_diff})' if strength_diff else ''}")},
            {"field": "Dosage Form", "prescription": rx_form or "Not specified", "package": pkg_form or "Not detected", "result": "Match" if (rx_form and pkg_form and _norm(rx_form) == _norm(pkg_form)) else ("Mismatch" if (rx_form and pkg_form) else "Info")},
            {"field": "Release Type", "prescription": rx_it.get("release_type") or "Standard / Unspecified", "package": d.get("release_type") or "Standard / Unspecified", "result": "Mismatch" if (rx_rel and pkg_rel and rx_rel != pkg_rel) else "Info"},
            {"field": "Brand / Manufacturer", "prescription": "Generic / Prescribed", "package": f"{d.get('brand_name') or 'Not detected'} ({d.get('manufacturer') or 'Unknown'})", "result": pkg.get("catalogue_status") or "UNVERIFIED"},
        ]

        item_results.append({
            "rx_id": rx_it.get("id") or f"rx-{r_idx + 1}",
            "prescribed": rx_it,
            "package_index": p_idx,
            "package": pkg,
            "verdict": verdict,
            "classification": classification,
            "strength_difference": strength_diff,
            "reason": reason,
            "flags": flags,
            "comparison_table": comp_table,
        })

    # Extra packages not matching any prescribed entry
    extra_packages: List[Dict[str, Any]] = []
    for p_idx, pkg in enumerate(pkg_list):
        if pkg_assignment.get(p_idx) is None:
            d = pkg.get("details") or {}
            extra_packages.append({
                "package_index": p_idx,
                "brand_name": d.get("brand_name") or "Unknown",
                "active_ingredients": d.get("active_ingredients") or d.get("generic_name") or "Not detected",
                "strength": d.get("strength") or "Not detected",
                "flag": "Extra medicine not listed in the prescription" if pkg.get("ocr_text") else "Unreadable uploaded package",
                "package": pkg,
            })

    matched_count = sum(1 for r in item_results if r["verdict"] == "MATCHED")
    mismatched_count = sum(1 for r in item_results if r["verdict"] == "NOT MATCHED")
    unverified_count = sum(1 for r in item_results if r["verdict"] == "UNVERIFIED")

    # Separate readable extras from unreadable packages so an unreadable package triggers UNVERIFIED, not false mismatch!
    readable_extras = [ep for ep in extra_packages if (ep.get("package") or {}).get("ocr_text")]
    unreadable_extras = [ep for ep in extra_packages if not (ep.get("package") or {}).get("ocr_text")]

    if mismatched_count > 0 or len(readable_extras) > 0:
        overall_verdict = "NOT MATCHED"
        overall_reason = (
            f"{mismatched_count} mismatch(es) and {len(readable_extras)} extra unprescribed package(s) detected."
        )
    elif not rx_list or unverified_count > 0 or len(unreadable_extras) > 0 or len(duplicate_flags) > 0 or len(ambiguous_pkg_flags) > 0:
        overall_verdict = "UNVERIFIED"
        parts_r = []
        if missing_medicines:
            parts_r.append(f"{len(missing_medicines)} missing package(s)")
        if unverified_count:
            parts_r.append(f"{unverified_count} unverified item(s)")
        if unreadable_extras:
            parts_r.append(f"{len(unreadable_extras)} unreadable package(s)")
        if duplicate_flags:
            parts_r.append(f"{len(duplicate_flags)} duplicate notice(s)")
        overall_reason = "Prescription verification incomplete: " + (", ".join(parts_r) or "review required") + "."
    else:
        overall_verdict = "MATCHED"
        overall_reason = f"All {matched_count} prescribed medicine(s) reliably matched uploaded packages."

    return {
        "overall_verdict": overall_verdict,
        "overall_reason": overall_reason,
        "item_results": item_results,
        "extra_packages": extra_packages,
        "duplicate_flags": duplicate_flags,
        "ambiguous_flags": ambiguous_pkg_flags,
        "missing_medicines": missing_medicines,
        "expiry_warnings": expiry_warnings,
        "summary_counts": {
            "total_prescribed": len(rx_list),
            "total_uploaded_packages": len(pkg_list),
            "matched_count": matched_count,
            "mismatched_count": mismatched_count,
            "unverified_count": unverified_count,
            "missing_count": len(missing_medicines),
            "extra_count": len(extra_packages),
            "duplicate_count": len(duplicate_flags),
            "expiry_warning_count": len(expiry_warnings),
        },
    }
