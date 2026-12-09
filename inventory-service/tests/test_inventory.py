"""Warehouses, products and stock rows."""
import jwt

from tests.conftest import add_stock, add_warehouse, headers_for


# ---------------- warehouses ----------------

def test_create_warehouse_uppercases_code(client):
    created = add_warehouse(client, "blr", "Bengaluru")
    assert created["code"] == "BLR"


def test_duplicate_warehouse_code(client, warehouses):
    response = client.post("/warehouses/", json={"code": "HYD", "name": "X", "city": "Y"})
    assert response.status_code == 409


def test_edit_warehouse(client, warehouses):
    hyd = warehouses[0]
    response = client.put(f"/warehouses/{hyd['id']}", json={"name": "HYD Main", "city": "Secunderabad"})
    assert response.json()["city"] == "Secunderabad"


# ---------------- stock rows ----------------

def test_stock_row(client, phone_case):
    assert phone_case["warehouse_code"] == "HYD"
    assert phone_case["quantity"] == 10
    assert phone_case["available"] == 10


def test_same_product_in_two_warehouses(client, phone_case):
    add_stock(client, "PHN-CASE", "Phone Case", "PUN", 4)
    rows = client.get("/inventory/").json()
    assert sorted((r["warehouse_code"], r["quantity"]) for r in rows) == [("HYD", 10), ("PUN", 4)]


def test_same_product_twice_in_one_warehouse_rejected(client, phone_case):
    response = client.post("/inventory/", json={
        "sku": "PHN-CASE", "product_name": "Phone Case", "warehouse_code": "HYD", "quantity": 1,
    })
    assert response.status_code == 409


def test_unknown_warehouse(client, warehouses):
    response = client.post("/inventory/", json={
        "sku": "X", "product_name": "X", "warehouse_code": "NOPE", "quantity": 1,
    })
    assert response.status_code == 404


def test_filter_by_warehouse(client, phone_case):
    add_stock(client, "CHG-USB", "USB Charger", "PUN", 5)
    assert [r["sku"] for r in client.get("/inventory/?warehouse=pun").json()] == ["CHG-USB"]


def test_add_stock(client, phone_case):
    response = client.patch(f"/inventory/{phone_case['id']}/add-stock", json={"quantity": 5})
    assert response.json()["quantity"] == 15


def test_quantity_must_be_positive(client, phone_case):
    response = client.patch(f"/inventory/{phone_case['id']}/add-stock", json={"quantity": 0})
    assert response.status_code == 422


def test_set_quantity_cannot_go_below_reserved(client, phone_case):
    client.post("/allocations/reserve", json={"items": [{"sku": "PHN-CASE", "quantity": 6}]})
    response = client.put(f"/inventory/{phone_case['id']}", json={"quantity": 5})
    assert response.status_code == 409
    assert client.put(f"/inventory/{phone_case['id']}", json={"quantity": 6}).status_code == 200


def test_cannot_delete_reserved_stock(client, phone_case):
    client.post("/allocations/reserve", json={"items": [{"sku": "PHN-CASE", "quantity": 1}]})
    assert client.delete(f"/inventory/{phone_case['id']}").status_code == 409


def test_delete_stock(client, phone_case):
    assert client.delete(f"/inventory/{phone_case['id']}").status_code == 204


# ---------------- product catalogue ----------------

def test_catalogue_adds_up_free_stock_across_warehouses(client, phone_case):
    add_stock(client, "PHN-CASE", "Phone Case", "PUN", 4)
    client.post("/allocations/reserve", json={"items": [{"sku": "PHN-CASE", "quantity": 3}]})
    catalogue = client.get("/products/", headers=headers_for("customer")).json()
    assert catalogue == [{"sku": "PHN-CASE", "name": "Phone Case", "available": 11}]


# ---------------- who may do what ----------------

def test_no_token_is_401(anonymous):
    assert anonymous.get("/inventory/").status_code == 401
    assert anonymous.get("/products/").status_code == 401


def test_customer_sees_catalogue_but_not_warehouse(client, phone_case):
    customer = headers_for("customer")
    assert client.get("/products/", headers=customer).status_code == 200
    assert client.get("/inventory/", headers=customer).status_code == 403
    assert client.get("/warehouses/", headers=customer).status_code == 403


def test_staff_can_view_and_restock_but_not_create_or_delete(client, phone_case):
    staff = headers_for("staff")
    assert client.get("/inventory/", headers=staff).status_code == 200
    assert client.get("/warehouses/", headers=staff).status_code == 200
    assert client.patch(f"/inventory/{phone_case['id']}/add-stock",
                        json={"quantity": 1}, headers=staff).status_code == 200
    assert client.post("/inventory/", headers=staff, json={
        "sku": "X", "product_name": "X", "warehouse_code": "HYD", "quantity": 1}).status_code == 403
    assert client.post("/warehouses/", headers=staff,
                       json={"code": "DEL", "name": "D", "city": "Delhi"}).status_code == 403
    assert client.delete(f"/inventory/{phone_case['id']}", headers=staff).status_code == 403


def test_forged_token_rejected(client):
    forged = jwt.encode({"sub": "1", "role": "admin", "iss": "shiptrack-auth",
                         "exp": 9999999999}, "wrong-secret", algorithm="HS256")
    response = client.get("/inventory/", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_health_is_public(anonymous):
    assert anonymous.get("/health").status_code == 200


def test_low_stock(client, phone_case):
    add_stock(client, "CHG-USB", "USB Charger", "HYD", 3)
    client.post("/allocations/reserve", json={"items": [{"sku": "PHN-CASE", "quantity": 6}]})
    low = client.get("/inventory/low-stock?threshold=4").json()
    assert [(r["sku"], r["available"]) for r in low] == [("CHG-USB", 3), ("PHN-CASE", 4)]
    assert client.get("/inventory/low-stock?threshold=2").json() == []
