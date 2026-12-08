import pytest

from app.services import shipment_service
from tests.conftest import NEW_SHIPMENT


def move(client, shipment_id, status):
    return client.patch(f"/shipments/{shipment_id}/status", json={"status": status})


# ---------------- creating shipments ----------------

def test_create_reserves_stock_and_starts_history(client, inventory, shipment):
    assert shipment["status"] == "CREATED"
    assert shipment["sku"] == "PHN-CASE" and shipment["quantity"] == 2
    assert shipment["tracking_number"].startswith("SHP-")
    assert inventory.calls == [("reserve", "PHN-CASE", 2)]

    history = client.get(f"/shipments/{shipment['id']}/history").json()
    assert [(h["from_status"], h["to_status"]) for h in history] == [(None, "CREATED")]


def test_create_fails_when_out_of_stock(client, inventory):
    inventory.status_code = 409
    response = client.post("/shipments/", json=NEW_SHIPMENT)
    assert response.status_code == 409
    assert client.get("/shipments/").json() == []


def test_create_fails_for_unknown_sku(client, inventory):
    inventory.status_code = 404
    assert client.post("/shipments/", json=NEW_SHIPMENT).status_code == 404


def test_create_when_inventory_is_down(client, inventory):
    inventory.down = True
    response = client.post("/shipments/", json=NEW_SHIPMENT)
    assert response.status_code == 503
    assert client.get("/shipments/").json() == []


def test_saga_rollback_releases_stock_if_saving_fails(client, inventory, monkeypatch):
    """
    Force the database save to fail (duplicate tracking number) AFTER
    stock was reserved. The service must release the stock again.
    """
    class SameId:
        hex = "abcdef1234567890"

    monkeypatch.setattr(shipment_service, "uuid4", lambda: SameId())

    assert client.post("/shipments/", json=NEW_SHIPMENT).status_code == 201
    inventory.calls.clear()

    response = client.post("/shipments/", json=NEW_SHIPMENT)  # same tracking no. -> DB error

    assert response.status_code == 500
    assert inventory.actions() == ["reserve", "release"]   # reserved, then undone
    assert len(client.get("/shipments/").json()) == 1


# ---------------- state machine ----------------

def test_full_happy_path_fulfils_stock_once(client, inventory, shipment):
    for status in ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"]:
        assert move(client, shipment["id"], status).status_code == 200

    assert inventory.actions() == ["reserve", "fulfil"]

    history = client.get(f"/shipments/{shipment['id']}/history").json()
    assert [h["to_status"] for h in history] == [
        "CREATED", "PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"
    ]


@pytest.mark.parametrize("jump", ["IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"])
def test_cannot_skip_steps(client, inventory, shipment, jump):
    response = move(client, shipment["id"], jump)
    assert response.status_code == 409
    assert "Invalid status transition" in response.json()["detail"]


def test_cannot_go_backwards(client, inventory, shipment):
    move(client, shipment["id"], "PICKED_UP")
    assert move(client, shipment["id"], "CREATED").status_code == 409


def test_same_status_is_a_no_op(client, inventory, shipment):
    assert move(client, shipment["id"], "CREATED").status_code == 200
    assert inventory.actions() == ["reserve"]


def test_cancel_releases_stock_and_is_final(client, inventory, shipment):
    response = move(client, shipment["id"], "CANCELLED")
    assert response.status_code == 200
    assert inventory.actions() == ["reserve", "release"]

    assert move(client, shipment["id"], "PICKED_UP").status_code == 409


def test_cannot_cancel_once_in_transit(client, inventory, shipment):
    move(client, shipment["id"], "PICKED_UP")
    move(client, shipment["id"], "IN_TRANSIT")
    assert move(client, shipment["id"], "CANCELLED").status_code == 409


def test_status_unchanged_if_inventory_fails(client, inventory, shipment):
    inventory.down = True
    assert move(client, shipment["id"], "CANCELLED").status_code == 503
    assert client.get(f"/shipments/{shipment['id']}").json()["status"] == "CREATED"


def test_unknown_status_rejected(client, inventory, shipment):
    assert move(client, shipment["id"], "TELEPORTED").status_code == 422


# ---------------- editing & deleting ----------------

def test_cannot_edit_delivered_shipment(client, inventory, shipment):
    for status in ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"]:
        move(client, shipment["id"], status)
    response = client.put(
        f"/shipments/{shipment['id']}",
        json={"customer_name": "X", "origin": "A", "destination": "B"},
    )
    assert response.status_code == 409


def test_delete_created_shipment_releases_stock(client, inventory, shipment):
    assert client.delete(f"/shipments/{shipment['id']}").status_code == 204
    assert inventory.actions() == ["reserve", "release"]


def test_cannot_delete_shipment_on_the_road(client, inventory, shipment):
    move(client, shipment["id"], "PICKED_UP")
    assert client.delete(f"/shipments/{shipment['id']}").status_code == 409


def test_track_by_tracking_number(client, inventory, shipment):
    tn = shipment["tracking_number"]
    assert client.get(f"/shipments/track/{tn}").json()["id"] == shipment["id"]
    assert len(client.get(f"/shipments/track/{tn}/history").json()) == 1
    assert client.get("/shipments/track/SHP-NOPE").status_code == 404
