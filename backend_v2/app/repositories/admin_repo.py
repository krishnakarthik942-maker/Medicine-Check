"""Repository for Admin CRUD, audit logs, screening history, users, imports, and settings."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import bcrypt

from app.database import get_connection, invalidate_medicine_count_cache
from app.importers.unified_importer import _make_dedup_key
from app.matching.composition_parser import (
    derive_dosage_form,
    derive_release_type,
    derive_route,
    normalize_text_key,
    parse_composition_components,
)
from app.repositories.medicine_repo import row_to_api_item


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AdminRepository:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path

    def log_audit(
        self,
        actor: str,
        action: str,
        target_type: str = "",
        target_id: str = "",
        details: str = "",
        outcome: str = "SUCCESS",
    ) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                "INSERT INTO audit_logs (actor, action, target_type, target_id, details, outcome, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (actor, action, target_type, target_id, details, outcome, _now()),
            )
            conn.commit()

    def log_package_screening(self, result: Dict[str, Any], user_id: Optional[int] = None) -> None:
        import json

        fields = result.get("extracted_fields") or {}
        now = _now()
        report_id = result.get("report_id") or ""
        brand = fields.get("brand_name") or fields.get("generic_name") or "Medicine Package"
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO package_screenings
                (report_id, status, category_code, brand_name, matched_medicine_id, expiry_status, confidence, ocr_text, user_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    result.get("status") or "UNVERIFIED",
                    result.get("category_code") or "C",
                    brand,
                    (result.get("catalogue_match") or {}).get("id"),
                    result.get("expiry_status") or "",
                    float(result.get("confidence") or 0.0),
                    (result.get("extracted_text") or "")[:400],
                    user_id,
                    now,
                ),
            )
            if user_id and report_id:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO reports (report_id, user_id, report_type, title, verdict, summary, result_json, created_at)
                    VALUES (?, ?, 'package', ?, ?, ?, ?, ?)
                    """,
                    (
                        report_id,
                        user_id,
                        f"Package Screening — {brand}",
                        result.get("status") or "UNVERIFIED",
                        (result.get("explanation") or "")[:240],
                        json.dumps(result),
                        now,
                    ),
                )
            conn.commit()

    def log_prescription_verification(self, mode: str, result: Dict[str, Any], user_id: Optional[int] = None) -> None:
        import json

        sc = result.get("summary_counts") or {}
        overall_verdict = result.get("overall_verdict") or result.get("verdict") or "UNVERIFIED"
        overall_reason = (result.get("overall_reason") or result.get("reason") or "")[:300]
        now = _now()
        report_id = result.get("report_id") or ""
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO prescription_verifications
                (report_id, mode, overall_verdict, overall_reason, total_prescribed, total_packages, matched_count, mismatched_count, unverified_count, prescription_confidence, user_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    mode,
                    overall_verdict,
                    overall_reason,
                    int(sc.get("total_prescribed", 1 if mode == "single" else 0)),
                    int(sc.get("total_uploaded_packages", 1 if mode == "single" else 0)),
                    int(sc.get("matched_count", 1 if overall_verdict == "MATCHED" else 0)),
                    int(sc.get("mismatched_count", 1 if overall_verdict == "NOT MATCHED" else 0)),
                    int(sc.get("unverified_count", 1 if overall_verdict == "UNVERIFIED" else 0)),
                    float(result.get("prescription_confidence") or 0.0),
                    user_id,
                    now,
                ),
            )
            vid = int(cur.lastrowid)
            for item in result.get("item_results") or []:
                rx = item.get("prescribed") or {}
                pkg = item.get("package") or {}
                d = pkg.get("details") or {}
                exp = pkg.get("expiry_info") or {}
                conn.execute(
                    """
                    INSERT INTO verification_items
                    (verification_id, rx_item_name, rx_strength, package_brand, package_strength, verdict, reason, expiry_status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        vid,
                        rx.get("name") or "",
                        rx.get("combined_strength") or "",
                        d.get("brand_name") or "",
                        d.get("strength") or "",
                        item.get("verdict") or "UNVERIFIED",
                        (item.get("reason") or "")[:240],
                        exp.get("expiry_status") or "",
                        now,
                    ),
                )
            if user_id and report_id:
                rtype = "prescription_multi" if mode == "multi" else "prescription_single"
                conn.execute(
                    """
                    INSERT OR REPLACE INTO reports (report_id, user_id, report_type, title, verdict, summary, result_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        report_id,
                        user_id,
                        rtype,
                        f"Prescription Verification ({mode})",
                        overall_verdict,
                        overall_reason[:240],
                        json.dumps(result),
                        now,
                    ),
                )
            conn.commit()

    def get_admin_row(self, username: str) -> Optional[sqlite3.Row]:
        with get_connection(self.db_path) as conn:
            return conn.execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()

    def get_db_status(self) -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0])
            verified = int(conn.execute("SELECT COUNT(*) FROM medicines WHERE verified = 1").fetchone()[0])
            audit_count = int(conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0])
        return {
            "status": "connected",
            "total_medicines": total,
            "verified_medicines": verified,
            "unverified_medicines": total - verified,
            "audit_logs_count": audit_count,
        }

    def get_dashboard(self) -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            total_users = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
            total_meds = int(conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0])
            verified_meds = int(conn.execute("SELECT COUNT(*) FROM medicines WHERE verified = 1").fetchone()[0])
            conflict_meds = int(conn.execute("SELECT COUNT(*) FROM medicines WHERE has_conflict = 1").fetchone()[0])
            pkg_cnt = int(conn.execute("SELECT COUNT(*) FROM package_screenings").fetchone()[0])
            rx_cnt = int(conn.execute("SELECT COUNT(*) FROM prescription_verifications").fetchone()[0])

            pkg_matched = int(conn.execute("SELECT COUNT(*) FROM package_screenings WHERE status = 'MATCHED'").fetchone()[0])
            pkg_not_matched = int(conn.execute("SELECT COUNT(*) FROM package_screenings WHERE status = 'NOT MATCHED'").fetchone()[0])
            pkg_unverified = int(conn.execute("SELECT COUNT(*) FROM package_screenings WHERE status = 'UNVERIFIED'").fetchone()[0])

            rx_matched = int(conn.execute("SELECT COUNT(*) FROM prescription_verifications WHERE overall_verdict = 'MATCHED'").fetchone()[0])
            rx_not_matched = int(conn.execute("SELECT COUNT(*) FROM prescription_verifications WHERE overall_verdict = 'NOT MATCHED'").fetchone()[0])
            rx_unverified = int(conn.execute("SELECT COUNT(*) FROM prescription_verifications WHERE overall_verdict = 'UNVERIFIED'").fetchone()[0])

            exp_warn = int(
                conn.execute(
                    "SELECT COUNT(*) FROM package_screenings WHERE expiry_status IN ('EXPIRED', 'EXPIRY UNVERIFIED')"
                ).fetchone()[0]
            )

            recent_pkg = [
                {
                    "id": f"pkg-{r['id']}",
                    "event_type": "package",
                    "verdict": r["status"],
                    "expiry_status": r["expiry_status"] or "",
                    "summary": r["brand_name"] or "Package upload",
                    "created_at": r["created_at"],
                }
                for r in conn.execute("SELECT id, status, expiry_status, brand_name, created_at FROM package_screenings ORDER BY id DESC LIMIT 5").fetchall()
            ]
            recent_rx = [
                {
                    "id": f"rx-{r['id']}",
                    "event_type": f"prescription ({r['mode']})",
                    "verdict": r["overall_verdict"],
                    "expiry_status": "",
                    "summary": r["overall_reason"] or "Prescription check",
                    "created_at": r["created_at"],
                }
                for r in conn.execute("SELECT id, mode, overall_verdict, overall_reason, created_at FROM prescription_verifications ORDER BY id DESC LIMIT 5").fetchall()
            ]
            recent = sorted(recent_pkg + recent_rx, key=lambda x: x["created_at"], reverse=True)[:10]

        total_events = pkg_cnt + rx_cnt
        return {
            "total_registered_users": total_users,
            "total_medicines": total_meds,
            "verified_medicines": verified_meds,
            "unverified_medicines": total_meds - verified_meds,
            "conflict_medicines": conflict_meds,
            "total_package_screenings": pkg_cnt,
            "total_prescription_verifications": rx_cnt,
            "matched_count": pkg_matched + rx_matched,
            "not_matched_count": pkg_not_matched + rx_not_matched,
            "unverified_verdicts_count": pkg_unverified + rx_unverified,
            "expiry_warnings_count": exp_warn,
            "historical_available": total_events > 0,
            "recent_activity": recent,
            "system_status": "Operational",
        }

    def create_medicine(self, data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        now = _now()
        brand = (data.get("brand_name") or "").strip()
        mfg = (data.get("manufacturer") or "").strip()
        active_ing = (data.get("active_ingredients") or "").strip()
        strength = (data.get("strength") or "").strip()
        form = (data.get("dosage_form") or "").strip() or derive_dosage_form(brand)
        route = (data.get("route") or "").strip() or derive_route(form)
        release_type = (data.get("release_type") or "").strip() or derive_release_type(brand)
        components = parse_composition_components(active_ing, None, strength)
        generic = (data.get("generic_name") or "").strip() or " + ".join(c["ingredient_name"] for c in components)
        strength_summary = strength or " + ".join(c["strength_text"] for c in components if c["strength_text"])
        dedup_key = _make_dedup_key(brand, mfg, strength_summary, form)
        verified_int = int(data.get("verified") or 0)
        ver_status = "VERIFIED" if verified_int else "UNVERIFIED"

        with get_connection(self.db_path) as conn:
            try:
                cur = conn.execute(
                    """
                    INSERT INTO medicines (
                        dedup_key, external_dataset_id, brand_name, normalized_brand,
                        generic_name, active_ingredients, strength_summary, dosage_form,
                        route, release_type, manufacturer_name, pack_size,
                        verification_status, verified, source_name, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        dedup_key,
                        "admin-created",
                        brand,
                        normalize_text_key(brand),
                        generic,
                        active_ing,
                        strength_summary,
                        form,
                        route,
                        release_type,
                        mfg,
                        data.get("pack_size") or "",
                        ver_status,
                        verified_int,
                        data.get("source") or "Admin",
                        now,
                        now,
                    ),
                )
                med_id = int(cur.lastrowid)
                for idx, comp in enumerate(components, start=1):
                    conn.execute(
                        "INSERT OR IGNORE INTO medicine_compositions (medicine_id, ingredient_name, normalized_ingredient, strength_value, strength_unit, strength_text, position) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (med_id, comp["ingredient_name"], comp["normalized_ingredient"], comp["strength_value"], comp["strength_unit"], comp["strength_text"], idx),
                    )
                conn.commit()
                row = conn.execute("SELECT * FROM medicines WHERE id = ?", (med_id,)).fetchone()
            except sqlite3.IntegrityError:
                raise FileExistsError("Medicine with matching brand, manufacturer, strength, and dosage form already exists")

        invalidate_medicine_count_cache(self.db_path)
        self.log_audit(actor, "MEDICINE_CREATED", "medicine", str(med_id), brand, "SUCCESS")
        return row_to_api_item(row)

    def update_medicine(self, med_id: int, updates: Dict[str, Any], actor: str) -> Optional[Dict[str, Any]]:
        col_map = {
            "brand_name": "brand_name",
            "generic_name": "generic_name",
            "active_ingredients": "active_ingredients",
            "strength": "strength_summary",
            "dosage_form": "dosage_form",
            "route": "route",
            "release_type": "release_type",
            "manufacturer": "manufacturer_name",
        }
        sql_parts: List[str] = []
        params: List[Any] = []
        for req_k, db_col in col_map.items():
            if updates.get(req_k) is not None:
                val = str(updates[req_k]).strip()
                sql_parts.append(f"{db_col} = ?")
                params.append(val)
                if req_k == "brand_name":
                    sql_parts.append("normalized_brand = ?")
                    params.append(normalize_text_key(val))
        if updates.get("verification_status") is not None:
            vs = str(updates["verification_status"]).upper()
            sql_parts.append("verification_status = ?")
            params.append(vs)
            sql_parts.append("verified = ?")
            params.append(1 if vs == "VERIFIED" else 0)

        if not sql_parts:
            raise ValueError("No fields provided to update")

        sql_parts.append("updated_at = ?")
        params.append(_now())

        with get_connection(self.db_path) as conn:
            cur = conn.execute(f"UPDATE medicines SET {', '.join(sql_parts)} WHERE id = ?", (*params, med_id))
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM medicines WHERE id = ?", (med_id,)).fetchone()
            new_key = _make_dedup_key(row["brand_name"], row["manufacturer_name"] or "", row["strength_summary"] or "", row["dosage_form"] or "")
            conn.execute("UPDATE medicines SET dedup_key = ? WHERE id = ?", (new_key, med_id))
            conn.commit()
            row = conn.execute("SELECT * FROM medicines WHERE id = ?", (med_id,)).fetchone()

        self.log_audit(actor, "MEDICINE_UPDATED", "medicine", str(med_id), ", ".join(k for k, v in updates.items() if v is not None), "SUCCESS")
        return row_to_api_item(row)

    def delete_medicine(self, med_id: int, actor: str) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM medicines WHERE id = ?", (med_id,))
            conn.commit()
            if cur.rowcount == 0:
                return False
        invalidate_medicine_count_cache(self.db_path)
        self.log_audit(actor, "MEDICINE_DELETED", "medicine", str(med_id), "", "SUCCESS")
        return True

    def get_catalogue_status(self) -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            agg = conn.execute(
                "SELECT COUNT(*) AS total, COALESCE(SUM(CASE WHEN verified = 1 THEN 1 ELSE 0 END), 0) AS verified, COALESCE(SUM(CASE WHEN has_conflict = 1 THEN 1 ELSE 0 END), 0) AS conflicts FROM medicines"
            ).fetchone()
            total = int(agg["total"])
            verified = int(agg["verified"])
            conflicts = int(agg["conflicts"])
            imports = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, filename, source_name, records_total, records_created AS inserted_count, records_skipped AS skipped_count, records_rejected, conflict_count, status, backup_path, actor, created_at FROM import_history ORDER BY id DESC LIMIT 25"
                ).fetchall()
            ]
        return {
            "total_records": total,
            "verified_records": verified,
            "unverified_records": total - verified,
            "conflict_records": conflicts,
            "imports": imports,
        }

    def list_users(self) -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            admins = [dict(r) for r in conn.execute("SELECT id, username, role, created_at FROM admins ORDER BY id ASC").fetchall()]
            reg_users = [
                {
                    "id": r["id"],
                    "phone_masked": f"{r['phone_e164'][:3]} ******{r['phone_e164'][-4:]}" if len(r["phone_e164"]) >= 6 else "******",
                    "display_name": r["display_name"] or "",
                    "is_active": bool(r["is_active"]),
                    "created_at": r["created_at"],
                    "last_login_at": r["last_login_at"],
                }
                for r in conn.execute("SELECT id, phone_e164, display_name, is_active, created_at, last_login_at FROM users ORDER BY id DESC LIMIT 100").fetchall()
            ]
        return {
            "public_user_accounts_exist": len(reg_users) > 0,
            "registered_users_count": len(reg_users),
            "public_users_note": "Registered mobile OTP users (phone numbers masked for privacy; raw medical files are never exposed here).",
            "public_users": reg_users,
            "admin_accounts": admins,
        }

    def list_verification_activity(self, limit: int = 50) -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            pkg = [
                {
                    "id": f"pkg-{r['id']}",
                    "report_id": r["report_id"],
                    "event_type": "Package Screening",
                    "verdict": r["status"],
                    "expiry_status": r["expiry_status"] or "EXPIRY UNVERIFIED",
                    "summary": r["brand_name"] or "Uploaded package",
                    "created_at": r["created_at"],
                }
                for r in conn.execute("SELECT id, report_id, status, expiry_status, brand_name, created_at FROM package_screenings ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            ]
            rx = [
                {
                    "id": f"rx-{r['id']}",
                    "report_id": r["report_id"],
                    "event_type": f"Prescription ({r['mode']})",
                    "verdict": r["overall_verdict"],
                    "expiry_status": "",
                    "summary": f"{r['matched_count']} matched / {r['mismatched_count']} mismatched / {r['unverified_count']} unverified",
                    "created_at": r["created_at"],
                }
                for r in conn.execute("SELECT id, report_id, mode, overall_verdict, matched_count, mismatched_count, unverified_count, created_at FROM prescription_verifications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            ]
        combined = sorted(pkg + rx, key=lambda x: x["created_at"], reverse=True)[:limit]
        return {"items": combined, "total": len(combined)}

    def create_admin(self, username: str, password: str, role: str, actor: str) -> Dict[str, Any]:
        pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        now = _now()
        with get_connection(self.db_path) as conn:
            try:
                cur = conn.execute(
                    "INSERT INTO admins (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                    (username.strip(), pw_hash, role, now),
                )
                conn.commit()
                uid = int(cur.lastrowid)
            except sqlite3.IntegrityError:
                raise FileExistsError("Admin username already exists")
        self.log_audit(actor, "ADMIN_ACCOUNT_CREATED", "admin", username.strip(), "", "SUCCESS")
        return {"id": uid, "username": username.strip(), "role": role, "created_at": now}

    def delete_admin(self, user_id: int, actor: str) -> bool:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT id, username FROM admins WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return False
            if row["username"] == actor:
                raise PermissionError("Cannot delete currently signed-in admin account")
            conn.execute("DELETE FROM admins WHERE id = ?", (user_id,))
            conn.commit()
        self.log_audit(actor, "ADMIN_ACCOUNT_DELETED", "admin", row["username"], "", "SUCCESS")
        return True

    def list_audit_logs(self, limit: int = 50, offset: int = 0, action: str = "") -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            if action.strip():
                t = f"%{action.strip()}%"
                rows = conn.execute("SELECT * FROM audit_logs WHERE action LIKE ? ORDER BY id DESC LIMIT ? OFFSET ?", (t, limit, offset)).fetchall()
                total = int(conn.execute("SELECT COUNT(*) FROM audit_logs WHERE action LIKE ?", (t,)).fetchone()[0])
            else:
                rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
                total = int(conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0])
        return {"items": [dict(r) for r in rows], "total": total}

    def get_settings(self) -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT key, value FROM admin_settings").fetchall()
        raw_map = {r["key"]: r["value"] for r in rows}
        return {
            "supported": {
                "require_exact_ingredient_match": raw_map.get("require_exact_ingredient_match", "true") == "true",
                "log_all_admin_edits": raw_map.get("log_all_admin_edits", "true") == "true",
                "max_upload_mb": int(raw_map.get("max_upload_mb", "10")),
            },
            "unsupported": [
                {"key": "external_email_alerts", "label": "External SMTP Email Alerts (Not Configured / Disabled)"},
                {"key": "cloud_kms_rotation", "label": "Cloud KMS Auto-Rotation (Not Applicable Locally / Disabled)"},
            ],
        }

    def update_settings(self, updates: Dict[str, Any], actor: str) -> Dict[str, Any]:
        now = _now()
        changed: List[str] = []
        with get_connection(self.db_path) as conn:
            for k in ("require_exact_ingredient_match", "log_all_admin_edits"):
                if updates.get(k) is not None:
                    conn.execute(
                        "INSERT OR REPLACE INTO admin_settings (key, value, updated_by, updated_at) VALUES (?, ?, ?, ?)",
                        (k, "true" if updates[k] else "false", actor, now),
                    )
                    changed.append(k)
            if updates.get("max_upload_mb") is not None:
                conn.execute(
                    "INSERT OR REPLACE INTO admin_settings (key, value, updated_by, updated_at) VALUES (?, ?, ?, ?)",
                    ("max_upload_mb", str(updates["max_upload_mb"]), actor, now),
                )
                changed.append("max_upload_mb")
            conn.commit()
        self.log_audit(actor, "ADMIN_SETTINGS_UPDATED", "settings", details=", ".join(changed) or "none", outcome="SUCCESS")
        return self.get_settings()
