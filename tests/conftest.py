"""Shared test setup. Tests use an in-memory SQLite database, so MySQL is not needed."""

import os

# These must be set BEFORE the app is imported (config.py reads them at import time).
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app


@pytest.fixture(autouse=True)
def fresh_database():
    """Create empty tables before every test and drop them after, so tests stay independent."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


def register_and_login(client, name="Asha", email="asha@example.com", password="StrongPass1"):
    """Helper: create a user and return the Authorization header for them."""
    client.post("/auth/register", json={"name": name, "email": email, "password": password})
    response = client.post("/auth/login", data={"username": email, "password": password})
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth_headers(client):
    return register_and_login(client)
