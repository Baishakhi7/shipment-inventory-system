import json

import pytest

from app.database import SessionLocal
from app.models.shipment import OutboxEvent

from app.services import shipment_service
from tests.conftest import NEW_SHIPMENT


def outbox():
    """All events waiting in the outbox, oldest first, as dicts."""
    db = SessionLocal()
    try:
        rows = db.query(OutboxEvent).order_by(OutboxEvent.id).all()
        return [json.loads(row.payload) for row in rows]
    finally:
        db.close()


def move(client, shipment_id, status):
    return client.patch(f"/shipments/{shipment_id}/status", json={"status": status})


# ---------------- creating shipments ----------------

def test_create_reserves_all_items_and_starts_history(client, inventory, shipment):
    assert shipment["status"] == "CREATED"
    assert shipment["tracking_number"].startswith("SHP-")
    assert [(i["sku"], i["quantity"]) for i in shipment["items"]] == [("PHN-CASE", 2), ("CHG-USB", 1)]
    assert shipment["items"][0]["product_name"] == "Phn-Case"   # copied from inventory's answer

    # ONE reserve call for the whole order, with the destination
    assert inventory.calls == [("reserve", {
        "destination": "Pune",
        "items": [{"sku": "PHN-CASE", "quantity": 2}, {"sku": "CHG-USB", "quantity": 1}],
    })]

    history = client.get(f"/shipments/{shipment['id']}/history").json()
    assert [(h["from_status"], h["to_status"]) for h in history] == [(None, "CREATED")]


def test_origin_is_the_chosen_warehouse(client, inventory):
    inventory.warehouse = {"id": 2, "code": "PUN", "name": "Pune Hub", "city": "Pune"}
    created = client.post("/shipments/", json=NEW_SHIPMENT).json()
    assert created["warehouse_code"] == "PUN"
    assert created["origin"] == "Pune"


def test_create_fails_when_out_of_stock(client, inventory):
    inventory.status_code = 409
    inventory.detail = "No single warehouse has all of these items in stock"
    response = client.post("/shipments/", json=NEW_SHIPMENT)
    assert response.status_code == 409
    assert response.json()["detail"] == "No single warehouse has all of these items in stock"
    assert client.get("/shipments/").json() == []


def test_create_fails_for_unknown_sku(client, inventory):
    inventory.status_code = 404
    inventory.detail = "Unknown product(s): CHG-USB"
    response = client.post("/shipments/", json=NEW_SHIPMENT)
    assert response.status_code == 404
    assert "CHG-USB" in response.json()["detail"]


def test_order_validation(client, inventory):
    no_items = {**NEW_SHIPMENT, "items": []}
    duplicate = {**NEW_SHIPMENT, "items": [{"sku": "A", "quantity": 1}, {"sku": "A", "quantity": 2}]}
    assert client.post("/shipments/", json=no_items).status_code == 422
    assert client.post("/shipments/", json=duplicate).status_code == 422
    assert inventory.calls == []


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
    # The failed shipment's "created" event was rolled back with it
    assert [e["event_type"] for e in outbox()] == ["shipment.created"]
    assert inventory.calls[1][1] == {                        # ALL items released, at HYD
        "warehouse_code": "HYD",
        "items": [{"sku": "PHN-CASE", "quantity": 2}, {"sku": "CHG-USB", "quantity": 1}],
    }
    assert len(client.get("/shipments/").json()) == 1


# ---------------- state machine ----------------

def test_full_happy_path_emits_one_event_per_step(client, inventory, shipment):
    for status in ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"]:
        assert move(client, shipment["id"], status).status_code == 200

    # Inventory is NOT called synchronously any more - only the reserve
    assert inventory.actions() == ["reserve"]

    events = outbox()
    assert [e["event_type"] for e in events] == ["shipment.created"] + ["shipment.status_changed"] * 4
    delivered = events[-1]
    assert (delivered["from_status"], delivered["to_status"]) == ("OUT_FOR_DELIVERY", "DELIVERED")
    assert delivered["shipment"]["warehouse_code"] == "HYD"
    assert [i["sku"] for i in delivered["shipment"]["items"]] == ["PHN-CASE", "CHG-USB"]
    assert len({e["event_id"] for e in events}) == 5          # every event has its own id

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
    assert [e["event_type"] for e in outbox()] == ["shipment.created"]


def test_cancel_emits_event_and_is_final(client, inventory, shipment):
    response = move(client, shipment["id"], "CANCELLED")
    assert response.status_code == 200
    assert outbox()[-1]["to_status"] == "CANCELLED"

    assert move(client, shipment["id"], "PICKED_UP").status_code == 409


def test_cannot_cancel_once_in_transit(client, inventory, shipment):
    move(client, shipment["id"], "PICKED_UP")
    move(client, shipment["id"], "IN_TRANSIT")
    assert move(client, shipment["id"], "CANCELLED").status_code == 409


def test_status_changes_even_when_inventory_is_down(client, inventory, shipment):
    """The big win of events: delivery works while inventory is offline."""
    inventory.down = True
    for status in ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"]:
        assert move(client, shipment["id"], status).status_code == 200
    assert outbox()[-1]["to_status"] == "DELIVERED"   # waiting for the inventory worker


def test_unknown_status_rejected(client, inventory, shipment):
    assert move(client, shipment["id"], "TELEPORTED").status_code == 422


# ---------------- editing & deleting ----------------

def test_cannot_edit_delivered_shipment(client, inventory, shipment):
    for status in ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"]:
        move(client, shipment["id"], status)
    response = client.put(
        f"/shipments/{shipment['id']}",
        json={"customer_name": "X", "destination": "B"},
    )
    assert response.status_code == 409


def test_delete_created_shipment_emits_event(client, inventory, shipment):
    assert client.delete(f"/shipments/{shipment['id']}").status_code == 204
    deleted = outbox()[-1]
    assert deleted["event_type"] == "shipment.deleted"
    assert deleted["shipment"]["status"] == "CREATED"   # tells inventory to release


def test_cannot_delete_shipment_on_the_road(client, inventory, shipment):
    move(client, shipment["id"], "PICKED_UP")
    assert client.delete(f"/shipments/{shipment['id']}").status_code == 409


def test_track_by_tracking_number(client, inventory, shipment):
    tn = shipment["tracking_number"]
    assert client.get(f"/shipments/track/{tn}").json()["tracking_number"] == tn
    assert len(client.get(f"/shipments/track/{tn}/history").json()) == 1
    assert client.get("/shipments/track/SHP-NOPE").status_code == 404


# ---------------- logins and permissions ----------------

from tests.conftest import headers_for  # noqa: E402

RIYA = headers_for("customer", sub="7", name="Riya Sharma")
RIYA_WITH_EMAIL = headers_for("customer", sub="7", name="Riya Sharma", email="riya@mail.com")
AMIT = headers_for("customer", sub="8", name="Amit")
STAFF = headers_for("staff", sub="50")


def test_no_token_is_401(anonymous):
    assert anonymous.get("/shipments/").status_code == 401
    assert anonymous.post("/shipments/", json=NEW_SHIPMENT).status_code == 401


def test_inventory_is_called_with_service_token(client, inventory, shipment):
    assert inventory.roles_seen == ["service"]


def test_customer_email_comes_from_login(client, inventory):
    from tests.conftest import token_for  # noqa: F401
    created = client.post("/shipments/", headers=RIYA_WITH_EMAIL, json=NEW_SHIPMENT).json()
    assert outbox()[-1]["shipment"]["customer_email"] == "riya@mail.com"
    assert created["customer_id"] == 7


def test_staff_can_set_customer_email(client, inventory):
    client.post("/shipments/", headers=STAFF, json={**NEW_SHIPMENT, "customer_email": "amit@mail.com"})
    assert outbox()[-1]["shipment"]["customer_email"] == "amit@mail.com"


def test_customer_orders_for_themselves(client, inventory):
    # Riya types someone else's name and id - both are ignored
    response = client.post("/shipments/", headers=RIYA,
                           json={**NEW_SHIPMENT, "customer_name": "Fake", "customer_id": 999})
    assert response.status_code == 201
    assert response.json()["customer_id"] == 7
    assert response.json()["customer_name"] == "Riya Sharma"


def test_customer_sees_only_own_shipments(client, inventory):
    client.post("/shipments/", headers=RIYA, json=NEW_SHIPMENT)
    client.post("/shipments/", headers=AMIT, json=NEW_SHIPMENT)
    client.post("/shipments/", headers=STAFF, json=NEW_SHIPMENT)

    assert len(client.get("/shipments/", headers=RIYA).json()) == 1
    assert len(client.get("/shipments/", headers=AMIT).json()) == 1
    assert len(client.get("/shipments/", headers=STAFF).json()) == 3


def test_customer_gets_404_for_someone_elses_shipment(client, inventory):
    amits = client.post("/shipments/", headers=AMIT, json=NEW_SHIPMENT).json()
    assert client.get(f"/shipments/{amits['id']}", headers=RIYA).status_code == 404
    assert client.get(f"/shipments/{amits['id']}/history", headers=RIYA).status_code == 404
    assert client.patch(f"/shipments/{amits['id']}/status", headers=RIYA,
                        json={"status": "CANCELLED"}).status_code == 404


def test_customer_can_cancel_own_but_not_move_it(client, inventory):
    mine = client.post("/shipments/", headers=RIYA, json=NEW_SHIPMENT).json()
    url = f"/shipments/{mine['id']}/status"
    assert client.patch(url, headers=RIYA, json={"status": "PICKED_UP"}).status_code == 403
    assert client.patch(url, headers=RIYA, json={"status": "CANCELLED"}).status_code == 200


def test_staff_moves_status_but_cannot_delete(client, inventory, shipment):
    assert move(client, shipment["id"], "PICKED_UP").status_code == 200
    response = client.patch(f"/shipments/{shipment['id']}/status", headers=STAFF,
                            json={"status": "IN_TRANSIT"})
    assert response.status_code == 200
    assert client.delete(f"/shipments/{shipment['id']}", headers=STAFF).status_code == 403


def test_customer_cannot_edit_details(client, inventory):
    mine = client.post("/shipments/", headers=RIYA, json=NEW_SHIPMENT).json()
    response = client.put(f"/shipments/{mine['id']}", headers=RIYA,
                          json={"customer_name": "X", "destination": "B"})
    assert response.status_code == 403


def test_public_tracking_hides_private_details(anonymous, client, inventory):
    created = client.post("/shipments/", headers=RIYA, json=NEW_SHIPMENT).json()
    public = anonymous.get(f"/shipments/track/{created['tracking_number']}")
    assert public.status_code == 200
    body = public.json()
    assert body["customer_name"] == "R***"
    assert "items" not in body and "customer_id" not in body
    assert anonymous.get(f"/shipments/track/{created['tracking_number']}/history").status_code == 200


def test_inventory_refusing_our_token_is_reported(client, inventory):
    inventory.status_code = 403
    response = client.post("/shipments/", json=NEW_SHIPMENT)
    assert response.status_code == 502
