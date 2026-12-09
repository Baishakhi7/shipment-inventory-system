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
def clear_cache():
    """No cached catalogue left over from another test."""
    from app import cache
    cache.invalidate_catalogue()
    yield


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


def add_warehouse(client, code, city):
    response = client.post("/warehouses/", json={"code": code, "name": f"{city} Hub", "city": city})
    assert response.status_code == 201, response.text
    return response.json()


def add_stock(client, sku, name, warehouse, quantity):
    response = client.post("/inventory/", json={
        "sku": sku, "product_name": name, "warehouse_code": warehouse, "quantity": quantity,
    })
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def warehouses(client):
    """Two warehouses: Hyderabad and Pune."""
    return add_warehouse(client, "HYD", "Hyderabad"), add_warehouse(client, "PUN", "Pune")


@pytest.fixture
def phone_case(client, warehouses):
    """10 phone cases in Hyderabad."""
    return add_stock(client, "PHN-CASE", "Phone Case", "HYD", 10)
