"""Inventory Worker: applying shipment events to stock."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from app.database import DATABASE_URL, SessionLocal
from app.event_handlers import handle_shipment_event
from app.stream_consumer import PermanentError
from tests.conftest import add_stock

ITEMS = [{"sku": "PHN-CASE", "quantity": 2}, {"sku": "CHG-USB", "quantity": 1}]


@pytest.fixture
def reserved_order(client, warehouses):
    """HYD: 10 cases + 5 chargers, with an order of 2 + 1 reserved."""
    add_stock(client, "PHN-CASE", "Phone Case", "HYD", 10)
    add_stock(client, "CHG-USB", "USB Charger", "HYD", 5)
    response = client.post("/allocations/reserve", json={"items": ITEMS})
    assert response.json()["warehouse"]["code"] == "HYD"


def event(event_type="shipment.status_changed", to_status="DELIVERED", status=None, event_id=None):
    return {
        "event_id": event_id or str(uuid4()),
        "event_type": event_type,
        "to_status": to_status,
        "shipment": {
            "tracking_number": "SHP-TEST0001",
            "status": status or to_status,
            "warehouse_code": "HYD",
            "items": ITEMS,
        },
    }


def apply(evt):
    db = SessionLocal()
    try:
        return handle_shipment_event(db, evt)
    finally:
        db.close()


def stock(client):
    rows = client.get("/inventory/?warehouse=HYD").json()
    return {r["sku"]: (r["quantity"], r["reserved_quantity"]) for r in rows}


def test_delivered_fulfils(client, reserved_order):
    assert apply(event(to_status="DELIVERED")) == "applied"
    assert stock(client) == {"PHN-CASE": (8, 0), "CHG-USB": (4, 0)}


def test_cancelled_releases(client, reserved_order):
    assert apply(event(to_status="CANCELLED")) == "applied"
    assert stock(client) == {"PHN-CASE": (10, 0), "CHG-USB": (5, 0)}


def test_deleted_while_created_releases(client, reserved_order):
    assert apply(event("shipment.deleted", to_status=None, status="CREATED")) == "applied"
    assert stock(client) == {"PHN-CASE": (10, 0), "CHG-USB": (5, 0)}


def test_deleted_after_cancel_does_nothing(client, reserved_order):
    assert apply(event("shipment.deleted", to_status=None, status="CANCELLED")) == "ignored"


def test_other_events_ignored(client, reserved_order):
    assert apply(event(to_status="IN_TRANSIT")) == "ignored"
    assert apply(event("shipment.created", to_status=None, status="CREATED")) == "ignored"
    assert stock(client) == {"PHN-CASE": (10, 2), "CHG-USB": (5, 1)}


def test_same_event_twice_changes_stock_once(client, reserved_order):
    """IDEMPOTENCY: Redis may deliver an event twice."""
    delivered = event(to_status="DELIVERED")
    assert apply(delivered) == "applied"
    assert apply(delivered) == "duplicate"
    assert stock(client) == {"PHN-CASE": (8, 0), "CHG-USB": (4, 0)}


def test_impossible_event_is_permanent_error_and_changes_nothing(client, reserved_order):
    too_much = event(to_status="DELIVERED")
    too_much["shipment"]["items"] = [{"sku": "PHN-CASE", "quantity": 9}]   # only 2 reserved
    with pytest.raises(PermanentError):
        apply(too_much)
    assert stock(client) == {"PHN-CASE": (10, 2), "CHG-USB": (5, 1)}
    # ...and the failed event is NOT marked processed (rolled back with it)
    db = SessionLocal()
    from app.models.inventory import ProcessedEvent
    assert db.get(ProcessedEvent, too_much["event_id"]) is None
    db.close()


@pytest.mark.skipif(DATABASE_URL.startswith("sqlite"), reason="needs real PostgreSQL")
def test_same_event_from_two_workers_at_once(client, reserved_order):
    """Two workers grab the same event at the same moment - stock still changes once."""
    delivered = event(to_status="DELIVERED")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = sorted(pool.map(lambda _: apply(delivered), range(2)))
    assert results == ["applied", "duplicate"]
    assert stock(client) == {"PHN-CASE": (8, 0), "CHG-USB": (4, 0)}
