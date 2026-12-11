import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.authentication import security as auth_sec  # noqa: E402
from app.config import JWT_ALGORITHM, JWT_SECRET  # noqa: E402
from app.importers.unified_importer import UnifiedImporter  # noqa: E402
from app.main import app  # noqa: E402
from scripts.create_admin import create_or_update_admin  # noqa: E402


@pytest.fixture()
def v2_client(tmp_path, monkeypatch):
    test_db = tmp_path / "v2_api_test.db"
    monkeypatch.setenv("MEDICINES_V2_DB_PATH", str(test_db))
    monkeypatch.setenv("ADMIN_ACCESS_KEY", "v2-super-secret-key")
    auth_sec._FAILED_LOGINS.clear()
    auth_sec._REVOKED_JTIS.clear()

    imp = UnifiedImporter(test_db)
    imp.seed_curated_aliases()
    imp.import_records(
        source_code="api_test",
        source_name="API Test",
        source_type="manual",
        source_path="test",
        source_url="",
        records=[
            {
                "brand_name": "Dolo 650",
                "generic_name": "Paracetamol",
                "active_ingredients": "Paracetamol 650 mg",
                "strength_summary": "650 mg",
                "dosage_form": "Tablet",
                "manufacturer_name": "Micro Labs",
                "verified": 1,
            }
        ],
    )
    create_or_update_admin("v2admin", "StrongAdminPass1!", db_path=test_db)
    with TestClient(app) as client:
        yield client


def test_public_endpoints_and_compatibility(v2_client):
    h = v2_client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["api_version"] == "v2"
    assert h.json()["medicines_count"] >= 1

    s = v2_client.get("/api/medicines/catalogue/search?q=Dolo")
    assert s.status_code == 200
    assert s.json()["total"] >= 1

    alt = v2_client.get("/api/medicines/alternatives?q=Dolo%20650&symptom=Fever&age=68")
    assert alt.status_code == 200
    assert alt.json()["original_medicine"]["brand_name"] == "Dolo 650"


def test_admin_security_crud_audit_health_and_settings(v2_client):
    # Unauthorized rejection
    for ep in (
        "/api/admin/dashboard",
        "/api/admin/db-status",
        "/api/admin/medicines",
        "/api/admin/catalogue/status",
        "/api/admin/users",
        "/api/admin/audit-logs",
        "/api/admin/system-health",
        "/api/admin/settings",
    ):
        assert v2_client.get(ep).status_code == 401

    # Bad access key & bad password
    assert v2_client.post("/api/admin/login", json={"access_key": "wrong", "username": "v2admin", "password": "StrongAdminPass1!"}).status_code == 401
    assert v2_client.post("/api/admin/login", json={"access_key": "v2-super-secret-key", "username": "v2admin", "password": "wrong"}).status_code == 401

    # Expired token rejected
    exp_tok = jwt.encode(
        {"sub": "v2admin", "role": "admin", "jti": "expired-v2", "exp": datetime.now(timezone.utc) - timedelta(minutes=2)},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    assert v2_client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {exp_tok}"}).status_code == 401

    # Rate limit after 5 failures
    for _ in range(5):
        v2_client.post("/api/admin/login", json={"access_key": "x", "username": "rl_user", "password": "y"})
    assert v2_client.post("/api/admin/login", json={"access_key": "x", "username": "rl_user", "password": "y"}).status_code == 429

    # Valid login
    login = v2_client.post("/api/admin/login", json={"access_key": "v2-super-secret-key", "username": "v2admin", "password": "StrongAdminPass1!"})
    assert login.status_code == 200
    tok = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    dash = v2_client.get("/api/admin/dashboard", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["total_medicines"] >= 1

    # Medicine CRUD + guarded delete
    c_resp = v2_client.post("/api/admin/medicines", headers=headers, json={"brand_name": "V2MedA", "generic_name": "Metformin", "active_ingredients": "Metformin 500 mg", "strength": "500 mg", "dosage_form": "Tablet", "manufacturer": "LabV2"})
    assert c_resp.status_code == 201
    mid = c_resp.json()["id"]
    assert v2_client.put(f"/api/admin/medicines/{mid}", headers=headers, json={"verification_status": "VERIFIED"}).json()["verification_status"] == "VERIFIED"
    assert v2_client.delete(f"/api/admin/medicines/{mid}", headers=headers).status_code == 400
    assert v2_client.delete(f"/api/admin/medicines/{mid}?confirm=true", headers=headers).status_code == 200

    # Real health checks & settings
    health = v2_client.get("/api/admin/system-health", headers=headers).json()
    assert any(c["name"] == "SQLite Database" and c["status"] == "Operational" for c in health["checks"])
    assert v2_client.put("/api/admin/settings", headers=headers, json={"max_upload_mb": 15}).json()["supported"]["max_upload_mb"] == 15

    # Audit logs must NEVER leak secret access key or passwords
    logs = str(v2_client.get("/api/admin/audit-logs", headers=headers).json())
    assert "v2-super-secret-key" not in logs
    assert "StrongAdminPass1!" not in logs

    # Logout revokes JWT immediately
    assert v2_client.post("/api/admin/logout", headers=headers).status_code == 200
    assert v2_client.get("/api/admin/dashboard", headers=headers).status_code == 401
