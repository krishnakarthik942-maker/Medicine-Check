"""Clinically conservative alternative medicine classification & age/duplicate safety service."""

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.database import get_connection
from app.matching.composition_parser import (
    canonicalize_ingredient,
    normalize_text_key,
    parse_composition_components,
)

EXACT_EQUIVALENT = "EXACT_EQUIVALENT"
POSSIBLE_ALTERNATIVE = "POSSIBLE_ALTERNATIVE"
NOT_EQUIVALENT = "NOT_EQUIVALENT"
UNVERIFIED = "UNVERIFIED"


def _signature(components: Sequence[Dict[str, str]]) -> Tuple[Tuple[str, str, str], ...]:
    return tuple(
        sorted(
            (
                c["normalized_ingredient"],
                (c.get("strength_value") or "").lower(),
                (c.get("strength_unit") or "").lower(),
            )
            for c in components
        )
    )


def _all_strengths_known(components: Sequence[Dict[str, str]]) -> bool:
    return bool(components) and all(bool(c.get("strength_value") and c.get("strength_unit")) for c in components)


def _fetch_components(conn: sqlite3.Connection, row: sqlite3.Row) -> List[Dict[str, str]]:
    comps = conn.execute(
        "SELECT ingredient_name, normalized_ingredient, strength_value, strength_unit, strength_text FROM medicine_compositions WHERE medicine_id = ? ORDER BY position ASC",
        (row["id"],),
    ).fetchall()
    if comps:
        return [dict(c) for c in comps]
    return parse_composition_components(row["active_ingredients"], None, row["strength_summary"])


def _find_original_row(conn: sqlite3.Connection, query: str) -> Optional[sqlite3.Row]:
    norm_q = normalize_text_key(query)
    if not norm_q:
        return None

    # 1. Exact normalized brand match first (prefer verified & active)
    row = conn.execute(
        """
        SELECT * FROM medicines
        WHERE normalized_brand = ?
        ORDER BY verified DESC, is_discontinued ASC, id ASC
        LIMIT 1
        """,
        (norm_q,),
    ).fetchone()
    if row:
        return row

    # 2. Brand prefix match ("Dolo 650" -> "Dolo 650 Tablet")
    row = conn.execute(
        """
        SELECT * FROM medicines
        WHERE normalized_brand LIKE ?
        ORDER BY verified DESC, is_discontinued ASC, LENGTH(brand_name) ASC
        LIMIT 1
        """,
        (f"{norm_q}%",),
    ).fetchone()
    if row:
        return row

    # 3. Ingredient / generic / synonym fallback (use indexed medicine_compositions first)
    canon = canonicalize_ingredient(query)
    canon_norm = normalize_text_key(canon)
    if canon_norm:
        row = conn.execute(
            """
            SELECT m.* FROM medicines m
            WHERE m.id IN (SELECT medicine_id FROM medicine_compositions WHERE normalized_ingredient = ?)
            ORDER BY m.verified DESC, m.is_discontinued ASC, LENGTH(m.brand_name) ASC
            LIMIT 1
            """,
            (canon_norm,),
        ).fetchone()
        if row:
            return row

    row = conn.execute(
        """
        SELECT * FROM medicines
        WHERE LOWER(generic_name) LIKE ? OR LOWER(active_ingredients) LIKE ?
        ORDER BY verified DESC, is_discontinued ASC, LENGTH(brand_name) ASC
        LIMIT 1
        """,
        (f"%{canon.lower()}%", f"%{canon.lower()}%"),
    ).fetchone()
    return row


def classify_candidate(
    orig_comps: Sequence[Dict[str, str]],
    cand_comps: Sequence[Dict[str, str]],
    orig_form: str,
    cand_form: str,
    orig_route: str,
    cand_route: str,
    orig_release: str,
    cand_release: str,
    cand_discontinued: bool,
) -> Tuple[str, str]:
    if not orig_comps or not cand_comps:
        return UNVERIFIED, "Active ingredient composition is incomplete or unverified."

    orig_ings = {c["normalized_ingredient"] for c in orig_comps}
    cand_ings = {c["normalized_ingredient"] for c in cand_comps}
    if orig_ings != cand_ings:
        if len(cand_ings) != len(orig_ings):
            return NOT_EQUIVALENT, "Different number of active ingredients (single vs combination product)."
        return NOT_EQUIVALENT, "Active ingredients differ from the reference medicine."

    if not _all_strengths_known(orig_comps) or not _all_strengths_known(cand_comps):
        return UNVERIFIED, "Same active ingredient(s), but strength information is incomplete."

    if _signature(orig_comps) != _signature(cand_comps):
        return NOT_EQUIVALENT, "Same active ingredient(s), but individual ingredient strengths differ."

    if orig_form and cand_form and orig_form.lower() != cand_form.lower():
        return NOT_EQUIVALENT, f"Dosage form differs ({cand_form} vs {orig_form})."

    if orig_route and cand_route and orig_route.lower() != cand_route.lower():
        return NOT_EQUIVALENT, f"Route differs ({cand_route} vs {orig_route})."

    if orig_release and cand_release and orig_release.lower() != cand_release.lower():
        return POSSIBLE_ALTERNATIVE, f"Release profile differs ({cand_release} vs {orig_release}); confirm with a clinician."

    if cand_discontinued:
        return NOT_EQUIVALENT, "Marked as discontinued in catalogue."

    if not orig_form or not cand_form:
        return POSSIBLE_ALTERNATIVE, "Active ingredients and strengths match, but dosage form must be confirmed with a pharmacist."

    return EXACT_EQUIVALENT, "Same active ingredient(s), individual strength(s), dosage form, and release type."


def _to_card(row: sqlite3.Row, comps: Sequence[Dict[str, str]], classification: str, reason: str) -> Dict[str, Any]:
    strength_display = row["strength_summary"] or " + ".join(c["strength_text"] for c in comps if c.get("strength_text"))
    return {
        "id": row["id"],
        "name": row["brand_name"],
        "brand_name": row["brand_name"],
        "generic_name": row["generic_name"] or " + ".join(c["ingredient_name"] for c in comps),
        "active_ingredients": row["active_ingredients"] or "",
        "strength_display": strength_display,
        "dosage_form": row["dosage_form"] or "",
        "route": row["route"] or "",
        "release_type": row["release_type"] or "",
        "manufacturer_name": row["manufacturer_name"] or "",
        "price_inr": row["price_inr"],
        "is_discontinued": bool(row["is_discontinued"]),
        "verification_status": row["verification_status"] or "UNVERIFIED",
        "classification": classification,
        "classification_reason": reason,
    }


def _age_warnings(age: Optional[int], orig_ings: set[str]) -> List[str]:
    warnings: List[str] = []
    if age is None:
        return warnings
    if age < 12:
        warnings.append(
            "Pediatric notice (age under 12): Adult tablet strengths may be inappropriate; consult a pediatrician before substituting or giving any medicine."
        )
    if age < 18 and any("aspirin" in i or "salicyl" in i for i in orig_ings):
        warnings.append("Age caution (< 18): Aspirin/salicylate-containing products carry Reye's syndrome risk in children and teenagers.")
    if age >= 65:
        warnings.append(
            "Older adult notice (65+): Kidney/liver clearance and drug interaction sensitivity may increase; verify any substitution with your doctor or pharmacist."
        )
    if "paracetamol" in orig_ings:
        warnings.append(
            "Duplicate ingredient warning: Many fever, cold, and pain products also contain Paracetamol. Do not combine multiple Paracetamol-containing products."
        )
    return warnings


def find_alternatives(
    db_path: Path,
    query: str,
    symptom: Optional[str] = None,
    age: Optional[int] = None,
    skip: int = 0,
    limit: int = 20,
) -> Dict[str, Any]:
    limit = max(1, min(limit, 50))
    skip = max(0, skip)

    safety_warning = (
        "This tool provides catalogue-based ingredient comparison only and does not prove clinical "
        "interchangeability, bioequivalence, or authenticity. Always confirm with a licensed doctor or pharmacist."
    )

    with get_connection(db_path) as conn:
        orig_row = _find_original_row(conn, query)
        if not orig_row:
            return {
                "query": query,
                "symptom": symptom,
                "age": age,
                "original_medicine": None,
                "source_medicine": None,
                "alternatives": [],
                "symptom_info": None,
                "age_warnings": _age_warnings(age, set()),
                "safety_warning": safety_warning,
                "total": 0,
                "exact_equivalent_count": 0,
                "possible_alternative_count": 0,
            }

        orig_comps = _fetch_components(conn, orig_row)
        orig_card = _to_card(orig_row, orig_comps, "ORIGINAL", "Reference medicine entered.")
        orig_ings = {c["normalized_ingredient"] for c in orig_comps}

        alternatives_all: List[Tuple[int, Dict[str, Any]]] = []
        if orig_ings:
            first_ing = next(iter(orig_ings))
            cand_rows = conn.execute(
                """
                SELECT m.* FROM medicines m
                WHERE m.id != ?
                  AND m.id IN (SELECT medicine_id FROM medicine_compositions WHERE normalized_ingredient = ?)
                ORDER BY m.is_discontinued ASC, m.verified DESC, m.id ASC
                LIMIT 250
                """,
                (orig_row["id"], first_ing),
            ).fetchall()

            cand_ids = [int(c["id"]) for c in cand_rows]
            comps_by_med: Dict[int, List[Dict[str, str]]] = {}
            if cand_ids:
                placeholders = ",".join("?" for _ in cand_ids)
                for cr in conn.execute(
                    f"SELECT medicine_id, ingredient_name, normalized_ingredient, strength_value, strength_unit, strength_text FROM medicine_compositions WHERE medicine_id IN ({placeholders}) ORDER BY medicine_id ASC, position ASC",
                    tuple(cand_ids),
                ).fetchall():
                    comps_by_med.setdefault(int(cr["medicine_id"]), []).append({
                        "ingredient_name": cr["ingredient_name"],
                        "normalized_ingredient": cr["normalized_ingredient"],
                        "strength_value": cr["strength_value"],
                        "strength_unit": cr["strength_unit"],
                        "strength_text": cr["strength_text"],
                    })

            for c_row in cand_rows:
                c_comps = comps_by_med.get(int(c_row["id"])) or parse_composition_components(
                    c_row["active_ingredients"], None, c_row["strength_summary"]
                )
                cls, reason = classify_candidate(
                    orig_comps,
                    c_comps,
                    orig_row["dosage_form"] or "",
                    c_row["dosage_form"] or "",
                    orig_row["route"] or "",
                    c_row["route"] or "",
                    orig_row["release_type"] or "",
                    c_row["release_type"] or "",
                    bool(c_row["is_discontinued"]),
                )
                order_rank = {
                    EXACT_EQUIVALENT: 0,
                    POSSIBLE_ALTERNATIVE: 1,
                    NOT_EQUIVALENT: 2,
                    UNVERIFIED: 3,
                }.get(cls, 4)
                alternatives_all.append((order_rank, _to_card(c_row, c_comps, cls, reason)))

        alternatives_all.sort(key=lambda x: (x[0], x[1]["name"].lower()))
        cards = [c for _, c in alternatives_all]
        exact_cnt = sum(1 for c in cards if c["classification"] == EXACT_EQUIVALENT)
        poss_cnt = sum(1 for c in cards if c["classification"] == POSSIBLE_ALTERNATIVE)

        symptom_info = None
        if symptom and symptom.strip():
            ing_disp = orig_card["generic_name"] or "not clearly identified"
            symptom_info = (
                f"You mentioned '{symptom.strip()}'. The reference product contains {ing_disp}. "
                "Do not take prescription-only medicines or change treatment based solely on a symptom."
            )

        return {
            "query": query,
            "symptom": symptom,
            "age": age,
            "original_medicine": orig_card,
            "source_medicine": orig_card,
            "alternatives": cards[skip : skip + limit],
            "symptom_info": symptom_info,
            "age_warnings": _age_warnings(age, orig_ings),
            "safety_warning": safety_warning,
            "total": len(cards),
            "exact_equivalent_count": exact_cnt,
            "possible_alternative_count": poss_cnt,
        }
