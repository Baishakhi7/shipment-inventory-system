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
os.environ.setdefault("JWT_SECRET", "test-secret")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from datetime import datetime, timedelta, timezone  # noqa: E402

import httpx  # noqa: E402
import jwt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import shipment_service  # noqa: E402


@pytest.fixture(autouse=True)
def clear_rate_limits():
    from app import rate_limit
    r = rate_limit.get_client()
    if r is not None:
        for key in r.scan_iter("ratelimit:*"):
            r.delete(key)
    yield


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def token_for(role, sub="1", name=None, email=None):
    """Make a real signed token, exactly like the Auth Service would."""
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(sub), "role": role, "name": name or role.title(), "email": email,
         "iss": "shiptrack-auth", "iat": now, "exp": now + timedelta(minutes=5)},
        os.environ["JWT_SECRET"],
        algorithm="HS256",
    )


def headers_for(role, sub="1", name=None, email=None):
    return {"Authorization": f"Bearer {token_for(role, sub, name, email)}"}


@pytest.fixture
def client():
    """By default every request is sent as an ADMIN."""
    return TestClient(app, headers=headers_for("admin", sub="100"))


@pytest.fixture
def anonymous():
    return TestClient(app)


class FakeInventory:
    """Pretends to be the Inventory Service's /allocations endpoints."""

    def __init__(self):
        self.calls = []          # e.g. [("reserve", {...payload...})]
        self.roles_seen = []     # role inside the token we were sent
        self.status_code = 200   # what to answer
        self.detail = None       # error message to send back
        self.down = False        # simulate the service being offline
        self.warehouse = {"id": 1, "code": "HYD", "name": "Hyderabad Hub", "city": "Hyderabad"}

    def post(self, url, json, timeout, headers=None):
        token = (headers or {}).get("Authorization", "").removeprefix("Bearer ")
        self.roles_seen.append(
            jwt.decode(token, os.environ["JWT_SECRET"], algorithms=["HS256"])["role"]
        )
        if self.down:
            raise httpx.ConnectError("inventory is down")

        action = url.rsplit("/", 1)[1]
        self.calls.append((action, json))

        if self.status_code != 200:
            return httpx.Response(self.status_code, json={"detail": self.detail or "error"})

        return httpx.Response(200, json={
            "warehouse": self.warehouse,
            "items": [
                {"sku": i["sku"], "product_name": i["sku"].title(), "quantity": i["quantity"]}
                for i in json["items"]
            ],
        })

    def actions(self):
        return [call[0] for call in self.calls]


@pytest.fixture
def inventory(monkeypatch):
    fake = FakeInventory()
    monkeypatch.setattr(shipment_service.httpx, "post", fake.post)
    return fake


NEW_SHIPMENT = {
    "customer_name": "Riya",
    "destination": "Pune",
    "items": [
        {"sku": "PHN-CASE", "quantity": 2},
        {"sku": "CHG-USB", "quantity": 1},
    ],
}


@pytest.fixture
def shipment(client, inventory):
    response = client.post("/shipments/", json=NEW_SHIPMENT)
    assert response.status_code == 201
    return response.json()
