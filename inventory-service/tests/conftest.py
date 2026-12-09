"""
Test setup for the Inventory Service.

By default tests use a throwaway SQLite file, so you can run them
without Docker. To test against real PostgreSQL (needed for the
concurrency test), set DATABASE_URL before running pytest, e.g.
  DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/test_db
"""
import os
import pathlib
import sys

# Must be set BEFORE the app (and its database engine) is imported
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_inventory.db")
os.environ.setdefault("JWT_SECRET", "test-secret")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from datetime import datetime, timedelta, timezone  # noqa: E402

import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    """Every test starts with empty tables."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def token_for(role, sub="1"):
    """Make a real signed token, exactly like the Auth Service would."""
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": sub, "role": role, "name": role.title(), "iss": "shiptrack-auth",
         "iat": now, "exp": now + timedelta(minutes=5)},
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )


def headers_for(role):
    return {"Authorization": f"Bearer {token_for(role)}"}


@pytest.fixture
def client():
    """By default every request is sent as an ADMIN."""
    return TestClient(app, headers=headers_for("admin"))


@pytest.fixture
def anonymous():
    """A client with no token at all."""
    return TestClient(app)


@pytest.fixture
def phone_case(client):
    """A product with 10 units in stock."""
    response = client.post(
        "/inventory/",
        json={"product_name": "Phone Case", "sku": "PHN-CASE", "quantity": 10},
    )
    assert response.status_code == 201
    return response.json()
