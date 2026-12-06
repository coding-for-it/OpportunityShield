from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import register_and_login

SCAM = (
    "Congratulations! You have been selected for a work-from-home job with a salary of "
    "₹50,000 per month. Pay ₹2,000 as a registration fee to confirm your position immediately."
)


def test_create_analysis(client, auth_headers):
    response = client.post("/analysis", json={"content": SCAM}, headers=auth_headers)
    assert response.status_code == 201
    body = response.json()
    assert body["risk_level"] == "Potentially Fraudulent"
    assert body["risk_score_label"] == "High"
    assert len(body["warning_signs"]) >= 3
    assert body["recommendation"]


def test_content_validation(client, auth_headers):
    assert client.post("/analysis", json={"content": "too short"}, headers=auth_headers).status_code == 422
    assert client.post("/analysis", json={}, headers=auth_headers).status_code == 422


def test_history_list_and_pagination(client, auth_headers):
    for i in range(3):
        client.post("/analysis", json={"content": f"{SCAM} (copy {i})"}, headers=auth_headers)

    all_rows = client.get("/analysis", headers=auth_headers).json()
    assert len(all_rows) == 3
    assert all_rows[0]["id"] > all_rows[-1]["id"]  # newest first
    assert "content" not in all_rows[0]  # list shows only a preview

    page = client.get("/analysis?skip=1&limit=1", headers=auth_headers).json()
    assert len(page) == 1

    assert client.get("/analysis?limit=500", headers=auth_headers).status_code == 422


def test_get_analysis_detail(client, auth_headers):
    created = client.post("/analysis", json={"content": SCAM}, headers=auth_headers).json()
    detail = client.get(f"/analysis/{created['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["content"] == SCAM


def test_missing_analysis_returns_404(client, auth_headers):
    assert client.get("/analysis/9999", headers=auth_headers).status_code == 404


def test_users_cannot_see_each_others_history(client, auth_headers):
    created = client.post("/analysis", json={"content": SCAM}, headers=auth_headers).json()

    other = register_and_login(client, name="Ravi", email="ravi@example.com")

    # Ravi's own list is empty
    assert client.get("/analysis", headers=other).json() == []
    # Ravi cannot read or delete Asha's analysis (404, not 403: we don't reveal it exists)
    assert client.get(f"/analysis/{created['id']}", headers=other).status_code == 404
    assert client.delete(f"/analysis/{created['id']}", headers=other).status_code == 404
    # ...and it is still there for Asha
    assert client.get(f"/analysis/{created['id']}", headers=auth_headers).status_code == 200


def test_delete_analysis(client, auth_headers):
    created = client.post("/analysis", json={"content": SCAM}, headers=auth_headers).json()
    assert client.delete(f"/analysis/{created['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"/analysis/{created['id']}", headers=auth_headers).status_code == 404


def test_unhandled_error_returns_clean_500():
    @app.get("/_boom")
    def boom():
        raise RuntimeError("secret internal detail")

    safe_client = TestClient(app, raise_server_exceptions=False)
    response = safe_client.get("/_boom")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "secret" not in response.text


def test_health_and_request_timing_header(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert "x-process-time-ms" in response.headers
