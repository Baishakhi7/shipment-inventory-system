from tests.conftest import NEW_SHIPMENT, headers_for


def make_order(client, destination="Pune", items=None):
    body = {**NEW_SHIPMENT, "destination": destination}
    if items:
        body["items"] = items
    return client.post("/shipments/", json=body).json()


def move_through(client, shipment_id, statuses):
    for status in statuses:
        client.patch(f"/shipments/{shipment_id}/status", json={"status": status})


def test_summary_numbers(client, inventory):
    a = make_order(client, "Pune")
    b = make_order(client, "Pune", [{"sku": "PHN-CASE", "quantity": 5}])
    c = make_order(client, "Delhi")
    move_through(client, a["id"], ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"])
    move_through(client, c["id"], ["CANCELLED"])

    data = client.get("/analytics/summary").json()
    assert data["total_shipments"] == 3
    assert (data["delivered"], data["cancelled"], data["in_progress"]) == (1, 1, 1)
    assert data["cancellation_rate"] == 33.3
    assert data["by_status"] == {"DELIVERED": 1, "CANCELLED": 1, "CREATED": 1}
    assert data["avg_delivery_hours"] is not None and data["avg_delivery_hours"] >= 0

    # cancelled order's items don't count: a (2+1) + b (5)
    assert data["top_products"][0] == {"sku": "PHN-CASE", "name": "Phn-Case", "units": 7}
    assert data["top_destinations"][0] == {"destination": "Pune", "count": 2}

    assert len(data["per_day"]) == 14
    assert data["per_day"][-1]["count"] == 3          # all made today
    assert sum(d["count"] for d in data["per_day"]) == 3
    assert b["id"]


def test_empty_summary(client, inventory):
    data = client.get("/analytics/summary").json()
    assert data["total_shipments"] == 0
    assert data["avg_delivery_hours"] is None
    assert data["cancellation_rate"] == 0.0


def test_customers_cannot_see_analytics(client, inventory):
    assert client.get("/analytics/summary", headers=headers_for("customer")).status_code == 403
