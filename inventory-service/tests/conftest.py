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
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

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


@pytest.fixture
def client():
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
