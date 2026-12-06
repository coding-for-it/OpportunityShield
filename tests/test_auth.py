from app.database import SessionLocal
from app.models import User


def test_register_success(client):
    response = client.post(
        "/auth/register",
        json={"name": "Asha", "email": "Asha@Example.com", "password": "StrongPass1"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "asha@example.com"  # lower-cased
    assert "password" not in body and "hashed_password" not in body


def test_password_is_stored_hashed(client):
    client.post(
        "/auth/register",
        json={"name": "Asha", "email": "asha@example.com", "password": "StrongPass1"},
    )
    with SessionLocal() as db:
        user = db.query(User).filter_by(email="asha@example.com").one()
        assert user.hashed_password != "StrongPass1"
        assert user.hashed_password.startswith("$2")  # bcrypt marker


def test_duplicate_email_rejected(client):
    payload = {"name": "Asha", "email": "asha@example.com", "password": "StrongPass1"}
    assert client.post("/auth/register", json=payload).status_code == 201
    assert client.post("/auth/register", json=payload).status_code == 409


def test_register_validation_errors(client):
    bad_email = {"name": "Asha", "email": "not-an-email", "password": "StrongPass1"}
    short_password = {"name": "Asha", "email": "a@example.com", "password": "short"}
    assert client.post("/auth/register", json=bad_email).status_code == 422
    assert client.post("/auth/register", json=short_password).status_code == 422


def test_login_success_returns_token(client):
    client.post(
        "/auth/register",
        json={"name": "Asha", "email": "asha@example.com", "password": "StrongPass1"},
    )
    response = client.post(
        "/auth/login", data={"username": "asha@example.com", "password": "StrongPass1"}
    )
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_wrong_password_and_unknown_user_look_the_same(client):
    client.post(
        "/auth/register",
        json={"name": "Asha", "email": "asha@example.com", "password": "StrongPass1"},
    )
    wrong_pw = client.post("/auth/login", data={"username": "asha@example.com", "password": "nope-nope"})
    unknown = client.post("/auth/login", data={"username": "ghost@example.com", "password": "nope-nope"})
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json() == unknown.json()


def test_protected_route_needs_token(client):
    assert client.get("/analysis").status_code == 401
    assert client.get("/analysis", headers={"Authorization": "Bearer garbage"}).status_code == 401
