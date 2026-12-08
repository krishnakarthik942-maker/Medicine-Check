from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app"] == "MEDICINE-CHECK"


def test_cors_preflight_localhost_5175():
    response = client.options(
        "/api/assistant/chat",
        headers={
            "Origin": "http://localhost:5175",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5175"


def test_cors_preflight_medicines_endpoints():
    for path in ["/api/medicines?limit=20", "/api/medicines/search"]:
        for origin in ["http://localhost:5175", "http://127.0.0.1:5175"]:
            response = client.options(
                path,
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            assert response.status_code == 200
            assert response.headers.get("access-control-allow-origin") == origin
