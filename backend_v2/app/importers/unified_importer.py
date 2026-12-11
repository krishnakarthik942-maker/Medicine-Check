"""Validated, transactional, idempotent unified medicine importer for backend_v2."""

import csv
import io
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.config import (
    BACKUPS_DIR,
    SOURCE_CURRENT_DB,
    SOURCE_KRISHNA_CSV,
    SOURCE_KRISHNA_SEED_JSON,
    SOURCE_RAGHU_DB,
)
from app.database import get_connection, init_database
from app.matching.composition_parser import (
    CURATED_COMBINATION_SYNONYMS,
    CURATED_GENERIC_SYNONYMS,
    INGREDIENT_INTENDED_USES,
    derive_dosage_form,
    derive_release_type,
    derive_route,
    normalize_text_key,
    parse_composition_components,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_dedup_key(brand: str, manufacturer: str, strength_summary: str, dosage_form: str) -> str:
    return "|".join([
        normalize_text_key(brand),
        normalize_text_key(manufacturer),
        normalize_text_key(strength_summary),
        normalize_text_key(dosage_form),
    ])


def _comp_signature(components: List[Dict[str, str]]) -> Tuple[Tuple[str, str, str], ...]:
    return tuple(
        sorted(
            (c["normalized_ingredient"], c["strength_value"], c["strength_unit"])
            for c in components
        )
    )


class UnifiedImporter:
    """Transactional, idempotent importer populating normalized backend_v2 tables."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        init_database(self.db_path)

    def _ensure_source(self, conn: sqlite3.Connection, code: str, name: str, source_type: str, path: str = "", url: str = "") -> int:
        row = conn.execute("SELECT id FROM data_sources WHERE code = ?", (code,)).fetchone()
        if row:
            return int(row["id"])
        cur = conn.execute(
            "INSERT INTO data_sources (code, name, source_type, source_path, source_url, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (code, name, source_type, path, url, _now()),
        )
        return int(cur.lastrowid)

    def seed_curated_aliases(self) -> int:
        now = _now()
        inserted = 0
        with get_connection(self.db_path) as conn:
            for alias, combo in CURATED_COMBINATION_SYNONYMS.items():
                canon = " + ".join(combo)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO medicine_aliases (medicine_id, alias_name, normalized_alias, canonical_name, alias_type, source) VALUES (NULL, ?, ?, ?, 'combination', 'curated')",
                    (alias, normalize_text_key(alias), canon),
                )
                inserted += cur.rowcount
            for alias, canon in CURATED_GENERIC_SYNONYMS.items():
                if normalize_text_key(alias) == normalize_text_key(canon):
                    continue
                cur = conn.execute(
                    "INSERT OR IGNORE INTO medicine_aliases (medicine_id, alias_name, normalized_alias, canonical_name, alias_type, source) VALUES (NULL, ?, ?, ?, 'synonym', 'curated')",
                    (alias, normalize_text_key(alias), canon),
                )
                inserted += cur.rowcount
            for ing_key, use_text in INGREDIENT_INTENDED_USES.items():
                canon = ing_key.title()
                conn.execute(
                    "INSERT OR IGNORE INTO ingredients (canonical_name, normalized_key, intended_use, created_at) VALUES (?, ?, ?, ?)",
                    (canon, normalize_text_key(canon), use_text, now),
                )
            conn.commit()
        return inserted

    def import_records(
        self,
        *,
        source_code: str,
        source_name: str,
        source_type: str,
        source_path: str,
        source_url: str,
        records: Iterable[Dict[str, Any]],
        filename: str = "",
        actor: str = "system",
        backup_path: str = "",
    ) -> Dict[str, Any]:
        now = _now()
        stats = {
            "source_code": source_code,
            "source_name": source_name,
            "source_rows": 0,
            "created": 0,
            "duplicates": 0,
            "rejected": 0,
            "conflicts": 0,
        }
        inserted_med_ids: List[int] = []

        with get_connection(self.db_path) as conn:
            conn.execute("PRAGMA synchronous = NORMAL")
            src_id = self._ensure_source(conn, source_code, source_name, source_type, source_path, source_url)

            # Warm caches for fast O(1) lookup across 255k rows
            mfg_cache: Dict[str, int] = {
                r["name"]: int(r["id"]) for r in conn.execute("SELECT id, name FROM manufacturers").fetchall()
            }
            ing_cache: Dict[str, int] = {
                r["canonical_name"]: int(r["id"]) for r in conn.execute("SELECT id, canonical_name FROM ingredients").fetchall()
            }
            existing_by_key: Dict[str, Tuple[int, str]] = {
                r["dedup_key"]: (int(r["id"]), normalize_text_key(r["active_ingredients"]))
                for r in conn.execute("SELECT id, dedup_key, active_ingredients FROM medicines").fetchall()
            }

            for raw in records:
                stats["source_rows"] += 1
                brand = (raw.get("brand_name") or "").strip()
                if not brand:
                    stats["rejected"] += 1
                    continue

                manufacturer = (raw.get("manufacturer_name") or "").strip()
                comp1 = (raw.get("comp1") or "").strip()
                comp2 = (raw.get("comp2") or "").strip()
                raw_active = (raw.get("active_ingredients") or "").strip()
                fallback_strength = (raw.get("strength_summary") or "").strip()

                components = parse_composition_components(
                    comp1 or raw_active,
                    comp2,
                    fallback_strength=fallback_strength,
                )
                active_display = raw_active or " + ".join(
                    p for p in (comp1, comp2) if p
                ) or " + ".join(
                    f"{c['ingredient_name']} {c['strength_text']}".strip() for c in components
                )
                generic_display = (raw.get("generic_name") or "").strip() or " + ".join(
                    c["ingredient_name"] for c in components
                )
                strength_summary = fallback_strength or " + ".join(
                    c["strength_text"] for c in components if c["strength_text"]
                )
                dosage_form = (raw.get("dosage_form") or "").strip() or derive_dosage_form(
                    brand, raw.get("pack_size")
                )
                route = (raw.get("route") or "").strip() or derive_route(dosage_form)
                release_type = (raw.get("release_type") or "").strip() or derive_release_type(
                    brand, raw.get("pack_size")
                )

                dedup_key = _make_dedup_key(brand, manufacturer, strength_summary, dosage_form)
                norm_active_incoming = normalize_text_key(active_display)

                if dedup_key in existing_by_key:
                    existing_id, existing_active_norm = existing_by_key[dedup_key]
                    stats["duplicates"] += 1
                    if (
                        existing_active_norm
                        and norm_active_incoming
                        and existing_active_norm != norm_active_incoming
                    ):
                        stats["conflicts"] += 1
                        note = f"Conflict from {source_name}: '{active_display}' vs existing."
                        conn.execute(
                            "UPDATE medicines SET has_conflict = 1, conflict_notes = COALESCE(conflict_notes || ' | ', '') || ?, updated_at = ? WHERE id = ?",
                            (note, now, existing_id),
                        )
                    # Enrich clinical metadata if incoming row carries approved_uses / warnings
                    if any(raw.get(k) for k in ("approved_uses", "warnings", "contraindications", "interactions")):
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO medicine_information
                            (medicine_id, product_identifier, approved_uses, common_side_effects, warnings, contraindications, interactions, storage_information, prescription_category, source_name, source_url, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                existing_id,
                                raw.get("product_identifier"),
                                raw.get("approved_uses"),
                                raw.get("common_side_effects"),
                                raw.get("warnings"),
                                raw.get("contraindications"),
                                raw.get("interactions"),
                                raw.get("storage_information"),
                                raw.get("prescription_category"),
                                raw.get("info_source_name") or source_name,
                                raw.get("info_source_url") or source_url,
                                now,
                            ),
                        )
                    continue

                mfg_id: Optional[int] = None
                if manufacturer:
                    if manufacturer not in mfg_cache:
                        c_mfg = conn.execute(
                            "INSERT OR IGNORE INTO manufacturers (name, normalized_name, address, created_at) VALUES (?, ?, ?, ?)",
                            (manufacturer, normalize_text_key(manufacturer), raw.get("manufacturer_address"), now),
                        )
                        if c_mfg.lastrowid:
                            mfg_cache[manufacturer] = int(c_mfg.lastrowid)
                        else:
                            r_m = conn.execute("SELECT id FROM manufacturers WHERE name = ?", (manufacturer,)).fetchone()
                            if r_m:
                                mfg_cache[manufacturer] = int(r_m["id"])
                    mfg_id = mfg_cache.get(manufacturer)

                ver_status = (raw.get("verification_status") or "").strip().upper()
                verified_int = int(raw.get("verified") or (1 if ver_status == "VERIFIED" else 0))
                if ver_status not in ("VERIFIED", "PROVISIONAL", "UNVERIFIED"):
                    ver_status = "VERIFIED" if verified_int else "UNVERIFIED"

                cur = conn.execute(
                    """
                    INSERT INTO medicines (
                        dedup_key, external_dataset_id, brand_name, normalized_brand,
                        generic_name, active_ingredients, strength_summary, dosage_form,
                        route, release_type, manufacturer_id, manufacturer_name,
                        pack_size, price_inr, is_discontinued, product_type,
                        verification_status, verified, source_id, source_name,
                        has_conflict, conflict_notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?)
                    """,
                    (
                        dedup_key,
                        raw.get("external_dataset_id") or "",
                        brand,
                        normalize_text_key(brand),
                        generic_display,
                        active_display,
                        strength_summary,
                        dosage_form,
                        route,
                        release_type,
                        mfg_id,
                        manufacturer,
                        raw.get("pack_size") or "",
                        raw.get("price_inr"),
                        1 if raw.get("is_discontinued") else 0,
                        raw.get("product_type") or "",
                        ver_status,
                        verified_int,
                        src_id,
                        raw.get("row_source") or source_name,
                        now,
                        now,
                    ),
                )
                med_id = int(cur.lastrowid)
                inserted_med_ids.append(med_id)
                existing_by_key[dedup_key] = (med_id, norm_active_incoming)
                stats["created"] += 1

                for idx, comp in enumerate(components, start=1):
                    ing_name = comp["ingredient_name"]
                    if ing_name not in ing_cache:
                        c_ing = conn.execute(
                            "INSERT OR IGNORE INTO ingredients (canonical_name, normalized_key, intended_use, created_at) VALUES (?, ?, ?, ?)",
                            (ing_name, normalize_text_key(ing_name), INGREDIENT_INTENDED_USES.get(ing_name.lower()), now),
                        )
                        if c_ing.lastrowid:
                            ing_cache[ing_name] = int(c_ing.lastrowid)
                        else:
                            r_i = conn.execute("SELECT id FROM ingredients WHERE canonical_name = ?", (ing_name,)).fetchone()
                            if r_i:
                                ing_cache[ing_name] = int(r_i["id"])
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO medicine_compositions
                        (medicine_id, ingredient_id, ingredient_name, normalized_ingredient, strength_value, strength_unit, strength_text, position)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            med_id,
                            ing_cache.get(ing_name),
                            ing_name,
                            comp["normalized_ingredient"],
                            comp["strength_value"],
                            comp["strength_unit"],
                            comp["strength_text"],
                            idx,
                        ),
                    )

                if any(raw.get(k) for k in ("approved_uses", "warnings", "contraindications", "interactions", "product_identifier")):
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO medicine_information
                        (medicine_id, product_identifier, approved_uses, common_side_effects, warnings, contraindications, interactions, storage_information, prescription_category, source_name, source_url, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            med_id,
                            raw.get("product_identifier"),
                            raw.get("approved_uses"),
                            raw.get("common_side_effects"),
                            raw.get("warnings"),
                            raw.get("contraindications"),
                            raw.get("interactions"),
                            raw.get("storage_information"),
                            raw.get("prescription_category"),
                            raw.get("info_source_name") or source_name,
                            raw.get("info_source_url") or source_url,
                            now,
                        ),
                    )

            imp_cur = conn.execute(
                """
                INSERT INTO import_history
                (source_name, filename, records_total, records_created, records_skipped, records_rejected, conflict_count, status, backup_path, reconciliation_json, actor, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?)
                """,
                (
                    source_name,
                    filename or source_path,
                    stats["source_rows"],
                    stats["created"],
                    stats["duplicates"],
                    stats["rejected"],
                    stats["conflicts"],
                    backup_path,
                    json.dumps(stats),
                    actor,
                    now,
                ),
            )
            import_id = int(imp_cur.lastrowid)
            if inserted_med_ids and len(inserted_med_ids) <= 20000:
                conn.executemany(
                    "INSERT INTO import_history_rows (import_id, medicine_id) VALUES (?, ?)",
                    [(import_id, mid) for mid in inserted_med_ids],
                )
            conn.commit()
            stats["import_id"] = import_id
        return stats

    def import_all_sources(
        self,
        krishna_seed_json: Optional[Path] = SOURCE_KRISHNA_SEED_JSON,
        krishna_csv: Optional[Path] = SOURCE_KRISHNA_CSV,
        raghu_db: Optional[Path] = SOURCE_RAGHU_DB,
        current_db: Optional[Path] = SOURCE_CURRENT_DB,
        preserve_admins: bool = True,
    ) -> Dict[str, Any]:
        """Run complete idempotent import across Krishna + Raghu + current DB and return reconciliation report."""
        self.seed_curated_aliases()
        per_source: List[Dict[str, Any]] = []

        # 1. Krishna CDSCO Seed JSON (5 richly annotated medicines)
        if krishna_seed_json and krishna_seed_json.exists():
            seed_rows = json.loads(krishna_seed_json.read_text(encoding="utf-8"))
            mapped = [
                {
                    "external_dataset_id": r.get("product_identifier") or f"cdsco-{idx+1}",
                    "brand_name": r.get("brand_name", ""),
                    "generic_name": r.get("generic_name", ""),
                    "active_ingredients": r.get("active_ingredients", ""),
                    "strength_summary": r.get("strength", ""),
                    "dosage_form": r.get("dosage_form", ""),
                    "manufacturer_name": r.get("manufacturer", ""),
                    "manufacturer_address": r.get("manufacturer_address"),
                    "product_identifier": r.get("product_identifier"),
                    "approved_uses": r.get("approved_uses"),
                    "common_side_effects": r.get("common_side_effects"),
                    "warnings": r.get("warnings"),
                    "interactions": r.get("interactions"),
                    "storage_information": r.get("storage_information"),
                    "prescription_category": r.get("prescription_category"),
                    "info_source_name": r.get("source_name"),
                    "info_source_url": r.get("source_url"),
                    "verification_status": r.get("verification_status", "PROVISIONAL"),
                }
                for idx, r in enumerate(seed_rows)
            ]
            per_source.append(
                self.import_records(
                    source_code="krishna_cdsco_seed",
                    source_name="Krishna CDSCO Seed",
                    source_type="json",
                    source_path=str(krishna_seed_json),
                    source_url="https://cdsco.gov.in/",
                    records=mapped,
                    filename=krishna_seed_json.name,
                )
            )

        # 2. Raghu / Current SQLite medicines table (1,502 curated Indian medicines)
        src_sqlite = current_db if (current_db and current_db.exists()) else raghu_db
        if src_sqlite and src_sqlite.exists():
            with sqlite3.connect(src_sqlite) as rconn:
                rconn.row_factory = sqlite3.Row
                rows = rconn.execute("SELECT * FROM medicines ORDER BY id ASC").fetchall()
                mapped_raghu = [
                    {
                        "external_dataset_id": f"raghu-{r['id']}",
                        "brand_name": r["brand_name"],
                        "generic_name": r["generic_name"] or "",
                        "active_ingredients": r["active_ingredients"] or "",
                        "strength_summary": r["strength"] or "",
                        "dosage_form": r["dosage_form"] or "",
                        "manufacturer_name": r["manufacturer"] or "",
                        "row_source": r["source"] or "Raghu Medicine DB",
                        "verified": int(r["verified"] or 0),
                    }
                    for r in rows
                ]
                if preserve_admins:
                    try:
                        admins = rconn.execute("SELECT username, password_hash, role, created_at FROM admins").fetchall()
                        with get_connection(self.db_path) as v2conn:
                            for a in admins:
                                v2conn.execute(
                                    "INSERT OR IGNORE INTO admins (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                                    (a["username"], a["password_hash"], a["role"], a["created_at"]),
                                )
                            v2conn.commit()
                    except sqlite3.OperationalError:
                        pass
            per_source.append(
                self.import_records(
                    source_code="raghu_medicines_db",
                    source_name="Raghu Medicines Database",
                    source_type="sqlite",
                    source_path=str(src_sqlite),
                    source_url="https://medicinenutri.com/",
                    records=mapped_raghu,
                    filename=src_sqlite.name,
                )
            )

        # 3. Krishna 253,973 Indian Medicine Catalogue CSV
        if krishna_csv and krishna_csv.exists():
            def _iter_csv():
                with krishna_csv.open("r", encoding="utf-8-sig", errors="replace") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        disc = str(row.get("Is_discontinued", "")).strip().upper() == "TRUE"
                        yield {
                            "external_dataset_id": f"krishna-csv-{row.get('id', '')}",
                            "brand_name": row.get("name", ""),
                            "manufacturer_name": row.get("manufacturer_name", ""),
                            "pack_size": row.get("pack_size_label", ""),
                            "product_type": row.get("type", ""),
                            "price_inr": (row.get("price(\u20b9)") or row.get("price(₹)") or "").strip() or None,
                            "is_discontinued": disc,
                            "comp1": row.get("short_composition1", ""),
                            "comp2": row.get("short_composition2", ""),
                            "row_source": "Krishna Indian Medicine Catalogue",
                            "verification_status": "UNVERIFIED",
                        }

            per_source.append(
                self.import_records(
                    source_code="krishna_indian_csv",
                    source_name="Krishna Indian Medicine CSV",
                    source_type="csv",
                    source_path=str(krishna_csv),
                    source_url="",
                    records=_iter_csv(),
                    filename=krishna_csv.name,
                )
            )

        with get_connection(self.db_path) as conn:
            final_meds = conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0]
            final_comps = conn.execute("SELECT COUNT(*) FROM medicine_compositions").fetchone()[0]
            final_aliases = conn.execute("SELECT COUNT(*) FROM medicine_aliases").fetchone()[0]
            final_info = conn.execute("SELECT COUNT(*) FROM medicine_information").fetchone()[0]
            final_mfgs = conn.execute("SELECT COUNT(*) FROM manufacturers").fetchone()[0]

        return {
            "sources": per_source,
            "total_source_rows": sum(s["source_rows"] for s in per_source),
            "total_imported": sum(s["created"] for s in per_source),
            "total_duplicates": sum(s["duplicates"] for s in per_source),
            "total_rejected": sum(s["rejected"] for s in per_source),
            "total_conflicts": sum(s["conflicts"] for s in per_source),
            "final_unique_medicines": final_meds,
            "final_compositions": final_comps,
            "final_aliases": final_aliases,
            "final_medicine_info": final_info,
            "final_manufacturers": final_mfgs,
        }

    def import_csv_bytes(self, raw_bytes: bytes, filename: str, actor: str) -> Dict[str, Any]:
        """Validate UTF-8 CSV upload, take pre-import .db.bak backup, and import safely."""
        try:
            text = raw_bytes.decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(text))
            rows = list(reader)
        except Exception as exc:
            raise ValueError(f"Invalid UTF-8 CSV format: {exc}")

        fields = [f.strip() for f in (reader.fieldnames or [])]
        if "brand_name" not in fields and "name" not in fields:
            raise ValueError("CSV must include a 'brand_name' or 'name' column")

        BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
        bak_name = f"v2_pre_import_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.db.bak"
        bak_path = BACKUPS_DIR / bak_name
        shutil.copy2(self.db_path, bak_path)

        mapped = []
        for r in rows:
            mapped.append({
                "brand_name": r.get("brand_name") or r.get("name") or "",
                "generic_name": r.get("generic_name") or "",
                "active_ingredients": r.get("active_ingredients") or "",
                "comp1": r.get("short_composition1") or "",
                "comp2": r.get("short_composition2") or "",
                "strength_summary": r.get("strength") or r.get("strength_summary") or "",
                "dosage_form": r.get("dosage_form") or "",
                "manufacturer_name": r.get("manufacturer") or r.get("manufacturer_name") or "",
                "pack_size": r.get("pack_size") or r.get("pack_size_label") or "",
                "verification_status": r.get("verification_status") or ("VERIFIED" if str(r.get("verified", "0")).strip() in ("1", "true", "VERIFIED") else "UNVERIFIED"),
            })

        res = self.import_records(
            source_code=f"admin_csv_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
            source_name=f"Admin CSV Import ({filename})",
            source_type="csv",
            source_path=filename,
            source_url="",
            records=mapped,
            filename=filename,
            actor=actor,
            backup_path=str(bak_path),
        )
        res["backup_filename"] = bak_name
        return res

    def rollback_import(self, import_id: int) -> int:
        with get_connection(self.db_path) as conn:
            imp = conn.execute("SELECT * FROM import_history WHERE id = ?", (import_id,)).fetchone()
            if not imp:
                raise LookupError("Import record not found")
            if imp["status"] == "ROLLED_BACK":
                raise ValueError("Import has already been rolled back")
            mids = [r[0] for r in conn.execute("SELECT medicine_id FROM import_history_rows WHERE import_id = ?", (import_id,)).fetchall()]
            removed = 0
            for mid in mids:
                c = conn.execute("DELETE FROM medicines WHERE id = ?", (mid,))
                removed += c.rowcount
            conn.execute("UPDATE import_history SET status = 'ROLLED_BACK' WHERE id = ?", (import_id,))
            conn.commit()
        return removed
