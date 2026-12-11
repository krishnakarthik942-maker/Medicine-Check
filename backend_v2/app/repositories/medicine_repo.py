"""Repository for querying and inspecting unified medicine records, compositions, and aliases."""

import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rapidfuzz import fuzz, process

from app.database import get_cached_medicine_count, get_connection
from app.matching.composition_parser import canonicalize_ingredient, normalize_text_key
from app.matching.medicine_normalizer import KNOWN_GENERIC_VOCAB


def _build_fts_match_expr(q_clean: str, canon_alias: str = "") -> str:
    """Build a safe FTS5 MATCH expression using alphanumeric prefix tokens."""
    def _tokens_to_expr(text: str) -> str:
        toks = [t for t in re.findall(r"[A-Za-z0-9]+", text.lower()) if t]
        if not toks:
            return ""
        return " AND ".join(f'"{t}"*' for t in toks[:6])

    primary = _tokens_to_expr(q_clean)
    if not primary:
        return ""
    if canon_alias and canon_alias.lower() != q_clean.lower():
        alias_expr = _tokens_to_expr(canon_alias)
        if alias_expr and alias_expr != primary:
            return f"({primary}) OR ({alias_expr})"
    return primary

_LABEL_STOPWORDS = {
    "over", "dose", "overdose", "injurious", "liver", "each", "uncoated", "tablet",
    "tablets", "contains", "dosage", "directed", "physician", "keep", "cool", "dry",
    "place", "protect", "light", "made", "india", "limited", "labs", "micro",
    "available", "pack", "road", "south", "trade", "mark", "regd", "mfg",
}


def row_to_api_item(row: sqlite3.Row, info_row: Optional[sqlite3.Row] = None) -> Dict[str, Any]:
    """Serialize a unified medicine row into a frontend-compatible payload preserving provenance."""
    ver_status = (row["verification_status"] or "UNVERIFIED").upper()
    verified_flag = bool(row["verified"]) or ver_status == "VERIFIED"
    active_ing = row["active_ingredients"] or ""
    generic_val = (row["generic_name"] or "").strip()
    strength_val = (row["strength_summary"] or "").strip()
    item: Dict[str, Any] = {
        "id": row["id"],
        "name": row["brand_name"],
        "brand_name": row["brand_name"],
        "generic_name": generic_val,
        "short_composition1": active_ing or generic_val,
        "short_composition2": "",
        "active_ingredients": active_ing,
        "strength": strength_val,
        "pack_size_label": row["pack_size"] or strength_val,
        "product_type": row["dosage_form"] or row["product_type"] or "",
        "dosage_form": row["dosage_form"] or "",
        "route": row["route"] or "",
        "release_type": row["release_type"] or "",
        "manufacturer_name": row["manufacturer_name"] or "",
        "manufacturer": row["manufacturer_name"] or "",
        "price_inr": row["price_inr"],
        "is_discontinued": bool(row["is_discontinued"]),
        "source": row["source_name"] or "Unified DB v2",
        "verification_status": ver_status,
        "verified": verified_flag,
        "has_conflict": bool(row["has_conflict"]),
        "conflict_notes": row["conflict_notes"],
        "dataset_id": row["external_dataset_id"] or f"med-{row['id']}",
        "updated_at": row["updated_at"],
    }
    if info_row is not None:
        item.update({
            "product_identifier": info_row["product_identifier"],
            "approved_uses": info_row["approved_uses"],
            "common_side_effects": info_row["common_side_effects"],
            "warnings": info_row["warnings"],
            "contraindications": info_row["contraindications"],
            "interactions": info_row["interactions"],
            "storage_information": info_row["storage_information"],
            "prescription_category": info_row["prescription_category"],
            "source_name": info_row["source_name"] or item["source"],
            "source_url": info_row["source_url"],
        })
    return item


class MedicineRepository:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path

    def count_all(self) -> int:
        return get_cached_medicine_count(self.db_path)

    def search_medicines(
        self,
        q: str = "",
        ingredient: str = "",
        strength: str = "",
        dosage_form: str = "",
        manufacturer: str = "",
        verified: Optional[int] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> Tuple[List[Dict[str, Any]], int, Optional[str]]:
        clauses: List[str] = []
        params: List[Any] = []
        q_clean = (q or "").strip()
        q_norm = normalize_text_key(q_clean)
        use_fts = False

        if q_norm:
            canon_alias = canonicalize_ingredient(q_clean)
            fts_expr = _build_fts_match_expr(q_clean, canon_alias)
            if fts_expr:
                use_fts = True
                clauses.append("medicines_fts MATCH ?")
                params.append(fts_expr)
            else:
                clauses.append(
                    "(m.normalized_brand LIKE ? OR LOWER(m.brand_name) LIKE ? OR LOWER(m.generic_name) LIKE ? OR LOWER(m.active_ingredients) LIKE ? OR LOWER(m.manufacturer_name) LIKE ?)"
                )
                params.extend([f"{q_norm}%", f"%{q_clean.lower()}%", f"%{q_clean.lower()}%", f"%{q_clean.lower()}%", f"%{q_clean.lower()}%"])

        if ingredient.strip():
            ing_c = canonicalize_ingredient(ingredient.strip()).lower()
            clauses.append("(LOWER(m.generic_name) LIKE ? OR LOWER(m.active_ingredients) LIKE ?)")
            params.extend([f"%{ing_c}%", f"%{ing_c}%"])

        if strength.strip():
            st_l = strength.strip().lower()
            clauses.append("(LOWER(m.strength_summary) LIKE ? OR LOWER(m.active_ingredients) LIKE ?)")
            params.extend([f"%{st_l}%", f"%{st_l}%"])

        if dosage_form.strip():
            clauses.append("LOWER(m.dosage_form) LIKE ?")
            params.append(f"%{dosage_form.strip().lower()}%")

        if manufacturer.strip():
            clauses.append("LOWER(m.manufacturer_name) LIKE ?")
            params.append(f"%{manufacturer.strip().lower()}%")

        if verified in (0, 1):
            clauses.append("m.verified = ?")
            params.append(verified)

        from_sql = "medicines m JOIN medicines_fts ON medicines_fts.rowid = m.id" if use_fts else "medicines m"
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        with get_connection(self.db_path) as conn:
            order_sql = "ORDER BY m.verified DESC, LENGTH(m.brand_name) ASC, m.id ASC" if q_norm else "ORDER BY m.verified DESC, m.id ASC"
            rows = conn.execute(
                f"SELECT m.* FROM {from_sql} {where_sql} {order_sql} LIMIT ? OFFSET ?",
                (*params, limit, offset),
            ).fetchall()
            if not clauses:
                total = get_cached_medicine_count(self.db_path)
            else:
                total = int(conn.execute(f"SELECT COUNT(*) FROM {from_sql} {where_sql}", tuple(params)).fetchone()[0])

            info_map: Dict[int, sqlite3.Row] = {}
            if rows:
                med_ids = [int(r["id"]) for r in rows]
                placeholders = ",".join("?" for _ in med_ids)
                for info_r in conn.execute(
                    f"SELECT * FROM medicine_information WHERE medicine_id IN ({placeholders})",
                    tuple(med_ids),
                ).fetchall():
                    info_map[int(info_r["medicine_id"])] = info_r
            items = [row_to_api_item(r, info_map.get(int(r["id"]))) for r in rows]

        suggestion: Optional[str] = None
        if q_norm and total == 0 and len(q_norm) >= 5:
            match = process.extractOne(q_clean, KNOWN_GENERIC_VOCAB, scorer=fuzz.ratio)
            if match and match[1] >= 80 and match[0].lower() != q_norm:
                suggestion = match[0]
        return items, total, suggestion

    def get_by_id(self, med_id: int) -> Optional[Dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM medicines WHERE id = ?", (med_id,)).fetchone()
            if not row:
                return None
            info = conn.execute("SELECT * FROM medicine_information WHERE medicine_id = ?", (med_id,)).fetchone()
            comps = [dict(c) for c in conn.execute("SELECT * FROM medicine_compositions WHERE medicine_id = ? ORDER BY position", (med_id,)).fetchall()]
        item = row_to_api_item(row, info)
        item["compositions"] = comps
        return item

    def match_ocr_text(self, text: str) -> Optional[Dict[str, Any]]:
        if not text:
            return None
        normalized = normalize_text_key(text)
        raw_tokens = [w.strip(".,:;()[]'\"") for w in text.replace("-", " ").split()]
        tokens = [w for w in raw_tokens if len(w) >= 3 and w.lower() not in _LABEL_STOPWORDS]
        pairs = [f"{tokens[i]} {tokens[i + 1]}" for i in range(len(tokens) - 1)]
        singles = [w for w in tokens if len(w) >= 5]

        with get_connection(self.db_path) as conn:
            seen = set()
            for phrase in pairs + singles:
                key = normalize_text_key(phrase)
                if not key or key in seen:
                    continue
                seen.add(key)
                row = conn.execute(
                    """
                    SELECT * FROM medicines
                    WHERE normalized_brand LIKE ? OR LOWER(generic_name) LIKE ? OR LOWER(active_ingredients) LIKE ?
                    ORDER BY verified DESC, LENGTH(brand_name) ASC, id ASC
                    LIMIT 1
                    """,
                    (f"{key}%", f"{key}%", f"{key}%"),
                ).fetchone()
                if row:
                    info = conn.execute("SELECT * FROM medicine_information WHERE medicine_id = ?", (row["id"],)).fetchone()
                    return row_to_api_item(row, info)
        return None

    def find_same_composition_candidates(self, generic_query: str, exclude_id: Optional[int] = None, limit: int = 5) -> List[Dict[str, Any]]:
        if not generic_query:
            return []
        first_ing = normalize_text_key(re.split(r"\s*\+\s*", generic_query)[0])
        if not first_ing:
            return []
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT m.* FROM medicines m
                WHERE (? IS NULL OR m.id != ?)
                  AND m.id IN (SELECT medicine_id FROM medicine_compositions WHERE normalized_ingredient = ?)
                ORDER BY m.verified DESC, m.id ASC
                LIMIT ?
                """,
                (exclude_id, exclude_id, first_ing, limit),
            ).fetchall()
        return [row_to_api_item(r) for r in rows]
