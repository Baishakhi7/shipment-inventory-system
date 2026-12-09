"""The product catalogue cache (needs a real Redis)."""
import os
from uuid import uuid4

import pytest

from app import cache
from app.database import SessionLocal
from app.event_handlers import handle_shipment_event
from tests.conftest import add_stock, headers_for

pytestmark = pytest.mark.skipif(not os.getenv("REDIS_URL"), reason="needs a real Redis (set REDIS_URL)")

CUSTOMER = headers_for("customer")


def catalogue(client):
    response = client.get("/products/", headers=CUSTOMER)
    return response.headers["X-Cache"], {p["sku"]: p["available"] for p in response.json()}


def test_second_read_comes_from_cache(client, phone_case):
    assert catalogue(client) == ("MISS", {"PHN-CASE": 10})
    assert catalogue(client) == ("HIT", {"PHN-CASE": 10})


def test_cache_has_an_expiry(client, phone_case):
    catalogue(client)
    ttl = cache.get_client().ttl(cache.CATALOGUE_KEY)
    assert 0 < ttl <= cache.CACHE_SECONDS


@pytest.mark.parametrize("change", ["restock", "new_product", "reserve", "set_quantity", "delete"])
def test_every_stock_change_clears_the_cache(client, phone_case, change):
    catalogue(client)                                       # fill the cache
    if change == "restock":
        client.patch(f"/inventory/{phone_case['id']}/add-stock", json={"quantity": 5})
    elif change == "new_product":
        add_stock(client, "CHG-USB", "USB Charger", "HYD", 3)
    elif change == "reserve":
        client.post("/allocations/reserve", json={"items": [{"sku": "PHN-CASE", "quantity": 4}]})
    elif change == "set_quantity":
        client.put(f"/inventory/{phone_case['id']}", json={"quantity": 7})
    elif change == "delete":
        client.delete(f"/inventory/{phone_case['id']}")

    status, data = catalogue(client)
    assert status == "MISS"                                 # rebuilt, not stale
    expected = {"restock": 15, "new_product": 10, "reserve": 6, "set_quantity": 7, "delete": 0}[change]
    assert data.get("PHN-CASE", 0) == expected


def test_worker_event_clears_the_cache(client, phone_case):
    client.post("/allocations/reserve", json={"items": [{"sku": "PHN-CASE", "quantity": 2}]})
    assert catalogue(client)[1] == {"PHN-CASE": 8}
    catalogue(client)                                       # cached
    db = SessionLocal()
    handle_shipment_event(db, {
        "event_id": str(uuid4()), "event_type": "shipment.status_changed", "to_status": "CANCELLED",
        "shipment": {"warehouse_code": "HYD", "items": [{"sku": "PHN-CASE", "quantity": 2}]},
    })
    db.close()
    assert catalogue(client) == ("MISS", {"PHN-CASE": 10})


def test_redis_down_falls_back_to_database(client, phone_case, monkeypatch):
    import redis
    monkeypatch.setattr(cache, "_client", redis.Redis(port=1, socket_timeout=0.2))
    assert catalogue(client) == ("MISS", {"PHN-CASE": 10})
