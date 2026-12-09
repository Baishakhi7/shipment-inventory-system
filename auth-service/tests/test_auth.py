from datetime import datetime, timedelta, timezone

import jwt

from app.security import JWT_SECRET, hash_password, verify_password
from tests.conftest import auth_header, login, make_user

RIYA = {"name": "Riya", "email": "Riya@Mail.com", "password": "secret123"}


# ---------------- passwords ----------------

def test_password_is_hashed_with_random_salt():
    a, b = hash_password("same-password"), hash_password("same-password")
    assert a != b                          # different salt -> different hash
    assert "same-password" not in a
    assert verify_password("same-password", a)
    assert not verify_password("wrong", a)


# ---------------- register ----------------

def test_register_creates_customer(client):
    response = client.post("/auth/register", json=RIYA)
    assert response.status_code == 201
    body = response.json()
    assert body["role"] == "customer"
    assert body["email"] == "riya@mail.com"         # stored lowercase
    assert "password" not in str(body)              # never returned


def test_register_cannot_choose_role(client):
    response = client.post("/auth/register", json={**RIYA, "role": "admin"})
    assert response.json()["role"] == "customer"    # extra field ignored


def test_duplicate_email_rejected(client):
    client.post("/auth/register", json=RIYA)
    again = client.post("/auth/register", json={**RIYA, "email": "riya@MAIL.com"})
    assert again.status_code == 409


def test_register_validation(client):
    assert client.post("/auth/register", json={**RIYA, "password": "short"}).status_code == 422
    assert client.post("/auth/register", json={**RIYA, "email": "not-an-email"}).status_code == 422


# ---------------- login ----------------

def test_login_returns_token_with_role(client):
    client.post("/auth/register", json=RIYA)
    response = login(client, "riya@mail.com", "secret123")
    assert response.status_code == 200
    body = response.json()
    payload = jwt.decode(body["access_token"], JWT_SECRET, algorithms=["HS256"],
                         issuer="shiptrack-auth")
    assert payload["role"] == "customer"
    assert payload["name"] == "Riya"
    assert body["user"]["email"] == "riya@mail.com"


def test_wrong_password_and_unknown_email_look_the_same(client):
    client.post("/auth/register", json=RIYA)
    wrong_password = login(client, "riya@mail.com", "nope-nope")
    unknown_email = login(client, "ghost@mail.com", "secret123")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_disabled_user_cannot_login(client):
    make_user("old@test.com", "password1", "staff", active=False)
    assert login(client, "old@test.com", "password1").status_code == 403


# ---------------- tokens ----------------

def test_me_needs_a_token(client):
    assert client.get("/auth/me").status_code == 401


def test_me_with_token(client):
    client.post("/auth/register", json=RIYA)
    headers = auth_header(client, "riya@mail.com", "secret123")
    assert client.get("/auth/me", headers=headers).json()["name"] == "Riya"


def test_tampered_token_rejected(client):
    """Change role to admin without the secret -> signature no longer matches."""
    client.post("/auth/register", json=RIYA)
    token = login(client, "riya@mail.com", "secret123").json()["access_token"]
    payload = jwt.decode(token, options={"verify_signature": False})
    payload["role"] = "admin"
    forged = jwt.encode(payload, "attacker-guess", algorithm="HS256")
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_expired_token_rejected(client):
    client.post("/auth/register", json=RIYA)
    expired = jwt.encode(
        {"sub": "1", "role": "customer", "iss": "shiptrack-auth",
         "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        JWT_SECRET, algorithm="HS256",
    )
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401
    assert "expired" in response.json()["detail"]


# ---------------- admin user management ----------------

def test_admin_creates_staff(client, admin_headers):
    response = client.post("/auth/users", headers=admin_headers,
                           json={"name": "Ravi", "email": "ravi@test.com",
                                 "password": "staffpass1", "role": "staff"})
    assert response.status_code == 201
    assert response.json()["role"] == "staff"
    assert login(client, "ravi@test.com", "staffpass1").status_code == 200


def test_customer_cannot_create_staff(client):
    client.post("/auth/register", json=RIYA)
    headers = auth_header(client, "riya@mail.com", "secret123")
    response = client.post("/auth/users", headers=headers,
                           json={"name": "X", "email": "x@test.com",
                                 "password": "password1", "role": "admin"})
    assert response.status_code == 403


def test_admin_lists_and_disables_users(client, admin_headers):
    client.post("/auth/register", json=RIYA)
    users = client.get("/auth/users", headers=admin_headers).json()
    riya = next(u for u in users if u["email"] == "riya@mail.com")

    off = client.patch(f"/auth/users/{riya['id']}/active?active=false", headers=admin_headers)
    assert off.json()["is_active"] is False
    assert login(client, "riya@mail.com", "secret123").status_code == 403


def test_admin_cannot_disable_self(client, admin_headers):
    me = client.get("/auth/me", headers=admin_headers).json()
    response = client.patch(f"/auth/users/{me['id']}/active?active=false", headers=admin_headers)
    assert response.status_code == 409
