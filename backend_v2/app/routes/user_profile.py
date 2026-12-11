"""Authenticated normal-user profile, private verification history, report download & privacy routes."""

import json
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.authentication.security import require_user
from app.config import get_db_path
from app.database import get_connection
from app.reports.pdf_builder import (
    generate_multi_prescription_pdf,
    generate_package_screening_pdf,
    generate_single_prescription_pdf,
)
from app.schemas.user import UserProfileUpdateRequest
from app.services.otp_service import mask_phone

router = APIRouter(prefix="/api/user", tags=["user-profile"])


@router.get("/profile")
def get_user_profile(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    return {
        "id": user["id"],
        "phone_e164": user["phone_e164"],
        "phone_masked": mask_phone(user["phone_e164"]),
        "display_name": user["display_name"],
        "retention_days": user["retention_days"],
    }


@router.put("/profile")
def update_user_profile(req: UserProfileUpdateRequest, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    updates = []
    params = []
    if req.display_name is not None:
        updates.append("display_name = ?")
        params.append(req.display_name.strip())
    if req.retention_days is not None:
        updates.append("retention_days = ?")
        params.append(req.retention_days)

    if updates:
        with get_connection(get_db_path()) as conn:
            conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", (*params, user["id"]))
            conn.commit()
            row = conn.execute("SELECT id, phone_e164, display_name, retention_days FROM users WHERE id = ?", (user["id"],)).fetchone()
    else:
        return get_user_profile(user)

    return {
        "id": int(row["id"]),
        "phone_e164": row["phone_e164"],
        "phone_masked": mask_phone(row["phone_e164"]),
        "display_name": row["display_name"] or "",
        "retention_days": int(row["retention_days"] or 90),
    }


@router.get("/history")
def get_user_history(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    with get_connection(get_db_path()) as conn:
        reports = [
            dict(r)
            for r in conn.execute(
                "SELECT report_id, report_type, title, verdict, summary, created_at FROM reports WHERE user_id = ? ORDER BY id DESC LIMIT 50",
                (user["id"],),
            ).fetchall()
        ]
    return {"items": reports, "total": len(reports)}


@router.get("/reports/{report_id}/download")
def download_own_report(report_id: str, user: Dict[str, Any] = Depends(require_user)) -> Response:
    with get_connection(get_db_path()) as conn:
        row = conn.execute("SELECT * FROM reports WHERE report_id = ?", (report_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if int(row["user_id"] or 0) != user["id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied: report belongs to another user")

    data = json.loads(row["result_json"])
    rtype = row["report_type"]
    if rtype == "package":
        pdf_bytes = generate_package_screening_pdf(data, [])
    elif rtype == "prescription_multi":
        pdf_bytes = generate_multi_prescription_pdf(data, None, [])
    else:
        pdf_bytes = generate_single_prescription_pdf(data, [])

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report_id}.pdf"'},
    )


@router.delete("/reports/{report_id}")
def delete_own_report(report_id: str, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    with get_connection(get_db_path()) as conn:
        row = conn.execute("SELECT user_id FROM reports WHERE report_id = ?", (report_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
        if int(row["user_id"] or 0) != user["id"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied: report belongs to another user")
        conn.execute("DELETE FROM reports WHERE report_id = ? AND user_id = ?", (report_id, user["id"]))
        conn.commit()
    return {"deleted": True, "report_id": report_id}


@router.delete("/history")
def clear_own_history(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    with get_connection(get_db_path()) as conn:
        cur = conn.execute("DELETE FROM reports WHERE user_id = ?", (user["id"],))
        conn.execute("DELETE FROM package_screenings WHERE user_id = ?", (user["id"],))
        conn.execute("DELETE FROM prescription_verifications WHERE user_id = ?", (user["id"],))
        conn.commit()
    return {"cleared_reports": cur.rowcount}
