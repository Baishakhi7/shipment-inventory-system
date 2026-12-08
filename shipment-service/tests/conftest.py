"""
Test setup for the Shipment Service.

The Inventory Service is NOT running during these tests. Instead we
replace httpx.patch with a fake ("mock") that records every call and
returns whatever answer the test wants. This lets us test our logic
on its own, including what happens when inventory is down.
"""
import os
import pathlib
import sys

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_shipment.db")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import shipment_service  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


class FakeInventory:
    """Pretends to be the Inventory Service."""

    def __init__(self):
        self.calls = []          # e.g. [("reserve", "PHN-CASE", 2)]
        self.status_code = 200   # what to answer
        self.down = False        # simulate the service being offline

    def patch(self, url, json, timeout):
        if self.down:
            raise httpx.ConnectError("inventory is down")
        sku, action = url.split("/inventory/sku/")[1].split("/")
        self.calls.append((action, sku, json["quantity"]))
        return httpx.Response(self.status_code, json={})

    def actions(self):
        return [call[0] for call in self.calls]


@pytest.fixture
def inventory(monkeypatch):
    fake = FakeInventory()
    monkeypatch.setattr(shipment_service.httpx, "patch", fake.patch)
    return fake


NEW_SHIPMENT = {
    "customer_name": "Riya",
    "origin": "Hyderabad",
    "destination": "Pune",
    "sku": "PHN-CASE",
    "quantity": 2,
}


@pytest.fixture
def shipment(client, inventory):
    response = client.post("/shipments/", json=NEW_SHIPMENT)
    assert response.status_code == 201
    return response.json()
