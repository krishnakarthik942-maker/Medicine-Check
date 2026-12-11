import io
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.authentication import security as auth_sec  # noqa: E402
from app.config import JWT_ALGORITHM, JWT_SECRET  # noqa: E402
from app.database import get_connection  # noqa: E402
from app.importers.unified_importer import UnifiedImporter  # noqa: E402
from app.main import app  # noqa: E402
from app.services import otp_service  # noqa: E402
from app.services.otp_service import OTPProvider  # noqa: E402
from scripts.create_admin import create_or_update_admin  # noqa: E402


class MockSMSProvider(OTPProvider):
    """Explicit test-only mock SMS provider; never represents real carrier delivery."""

    name = "mock_sms_test_only"

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send_otp(self, phone_e164: str, otp: str, ttl_seconds: int):
        self.sent.append((phone_e164, otp))
        return {
            "delivered": False,
            "delivery_mode": "mock_test",
            "message": "Mock SMS test delivery captured in memory.",
        }


@pytest.fixture()
def otp_env(tmp_path, monkeypatch):
    test_db = tmp_path / "otp_test.db"
    monkeypatch.setenv("MEDICINES_V2_DB_PATH", str(test_db))
    monkeypatch.setenv("ADMIN_ACCESS_KEY", "test-v2-access-key")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("OTP_DEV_MODE", "true")
    auth_sec._FAILED_LOGINS.clear()
    auth_sec._REVOKED_JTIS.clear()

    imp = UnifiedImporter(test_db)
    imp.seed_curated_aliases()
    imp.import_records(
        source_code="otp_test",
        source_name="Test",
        source_type="manual",
        source_path="",
        source_url="",
        records=[{"brand_name": "Dolo 650", "generic_name": "Paracetamol", "active_ingredients": "Paracetamol 650 mg", "strength_summary": "650 mg", "dosage_form": "Tablet", "manufacturer_name": "Micro Labs", "verified": 1}],
    )
    create_or_update_admin("admin1", "AdminPass123!", db_path=test_db)

    mock_sms = MockSMSProvider()
    monkeypatch.setattr(otp_service, "resolve_otp_provider", lambda: mock_sms)

    with TestClient(app) as client:
        yield client, mock_sms, test_db


def test_user_otp_registration_login_security_and_ownership(otp_env):
    client, mock_sms, db_path = otp_env

    # 1. Invalid phone rejected cleanly (too short -> 422, invalid prefix -> 400)
    assert client.post("/api/auth/otp/send", json={"phone": "12345"}).status_code == 422
    assert client.post("/api/auth/otp/send", json={"phone": "0000000000"}).status_code == 400

    # 2. Send OTP (+91 default) — OTP must NEVER appear in API JSON response
    send_r = client.post("/api/auth/otp/send", json={"phone": "9876543210"})
    assert send_r.status_code == 200
    data = send_r.json()
    cid = data["challenge_id"]
    sent_phone, otp_code = mock_sms.sent[-1]
    assert sent_phone == "+919876543210"
    assert otp_code not in str(data)

    # 3. Resend cooldown enforced immediately
    cd_r = client.post("/api/auth/otp/send", json={"phone": "9876543210"})
    assert cd_r.status_code == 429

    # 4. Wrong OTP rejected cleanly
    bad_v = client.post("/api/auth/otp/verify", json={"phone": "9876543210", "otp": "000000", "challenge_id": cid})
    assert bad_v.status_code == 400

    # 5. Correct OTP registers new user and returns bearer token
    ok_v = client.post("/api/auth/otp/verify", json={"phone": "9876543210", "otp": otp_code, "challenge_id": cid})
    assert ok_v.status_code == 200
    assert ok_v.json()["is_new_user"] is True
    user_a_tok = ok_v.json()["access_token"]
    user_a_headers = {"Authorization": f"Bearer {user_a_tok}"}

    # 6. Replay same OTP must fail
    replay = client.post("/api/auth/otp/verify", json={"phone": "9876543210", "otp": otp_code, "challenge_id": cid})
    assert replay.status_code == 400

    # 7. User A cannot access admin endpoints!
    assert client.get("/api/admin/dashboard", headers=user_a_headers).status_code == 403
    assert client.get("/api/admin/users", headers=user_a_headers).status_code == 403

    # 8. User A performs package detection while signed in -> report saved under User A
    img = Image.new("RGB", (200, 80), color="white")
    ImageDraw.Draw(img).text((10, 20), "Paracetamol 650 mg", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    det = client.post(
        "/api/detection/analyze",
        headers=user_a_headers,
        files={"file": ("dolo.png", buf.getvalue(), "image/png")},
        data={"manual_text": "Dolo 650 Paracetamol 650 mg Tablet"},
    )
    assert det.status_code == 200
    rep_id = det.json()["report_id"]

    hist_a = client.get("/api/user/history", headers=user_a_headers).json()
    assert hist_a["total"] == 1
    assert hist_a["items"][0]["report_id"] == rep_id

    # 9. Register User B -> User B CANNOT download or delete User A's report!
    client.post("/api/auth/otp/send", json={"phone": "9123456789"})
    _, otp_b = mock_sms.sent[-1]
    user_b_tok = client.post("/api/auth/otp/verify", json={"phone": "9123456789", "otp": otp_b}).json()["access_token"]
    user_b_headers = {"Authorization": f"Bearer {user_b_tok}"}

    assert client.get(f"/api/user/reports/{rep_id}/download", headers=user_b_headers).status_code == 403
    assert client.delete(f"/api/user/reports/{rep_id}", headers=user_b_headers).status_code == 403

    # User A can download own PDF
    dl_a = client.get(f"/api/user/reports/{rep_id}/download", headers=user_a_headers)
    assert dl_a.status_code == 200
    assert dl_a.content.startswith(b"%PDF-1.4")

    # 10. Existing user login sets is_new_user=False & logout revokes user session
    with get_connection(db_path) as conn:
        conn.execute("UPDATE otp_challenges SET resend_available_at = '2020-01-01T00:00:00+00:00'")
        conn.commit()
    client.post("/api/auth/otp/send", json={"phone": "9876543210"})
    _, otp_a2 = mock_sms.sent[-1]
    relogin = client.post("/api/auth/otp/verify", json={"phone": "9876543210", "otp": otp_a2})
    assert relogin.status_code == 200
    assert relogin.json()["is_new_user"] is False

    assert client.post("/api/auth/logout", headers=user_a_headers).status_code == 200
    assert client.get("/api/user/profile", headers=user_a_headers).status_code == 401


def test_otp_expiry_attempt_lockout_and_prod_guard(otp_env, monkeypatch):
    client, mock_sms, db_path = otp_env

    # Expired OTP check
    client.post("/api/auth/otp/send", json={"phone": "9988776655"})
    _, otp_exp = mock_sms.sent[-1]
    with get_connection(db_path) as conn:
        conn.execute("UPDATE otp_challenges SET expires_at = '2020-01-01T00:00:00+00:00'")
        conn.commit()
    assert client.post("/api/auth/otp/verify", json={"phone": "9988776655", "otp": otp_exp}).status_code == 400

    # Lockout after 5 incorrect attempts
    with get_connection(db_path) as conn:
        conn.execute("UPDATE otp_challenges SET resend_available_at = '2020-01-01T00:00:00+00:00'")
        conn.commit()
    client.post("/api/auth/otp/send", json={"phone": "9988776654"})
    for _ in range(4):
        assert client.post("/api/auth/otp/verify", json={"phone": "9988776654", "otp": "111111"}).status_code == 400
    assert client.post("/api/auth/otp/verify", json={"phone": "9988776654", "otp": "111111"}).status_code == 429

    # Development OTP provider must refuse to run in APP_ENV=production
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SMS_PROVIDER", "dev_console")
    with pytest.raises(Exception):
        otp_service.DevConsoleOTPProvider().send_otp("+919988776654", "123456", 300)

    # Admin 9-portal APIs (users masked phones, verifications, imports)
    monkeypatch.setenv("APP_ENV", "development")
    adm_tok = client.post(
        "/api/admin/login",
        json={"access_key": "test-v2-access-key", "username": "admin1", "password": "AdminPass123!"},
    ).json()["access_token"]
    ah = {"Authorization": f"Bearer {adm_tok}"}
    assert "total_registered_users" in client.get("/api/admin/dashboard", headers=ah).json()
    assert client.get("/api/admin/verifications", headers=ah).status_code == 200
    assert client.get("/api/admin/imports", headers=ah).status_code == 200
