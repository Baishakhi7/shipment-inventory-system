"""Brute-force protection on login and sign-up limits (needs a real Redis)."""
import os

import pytest

from app import rate_limit
from tests.conftest import login, make_user

pytestmark = pytest.mark.skipif(not os.getenv("REDIS_URL"), reason="needs a real Redis (set REDIS_URL)")


def test_login_locked_after_5_wrong_passwords(client):
    make_user("riya@test.com", "rightpass1", "customer")
    for _ in range(5):
        assert login(client, "riya@test.com", "wrong-pass").status_code == 401

    blocked = login(client, "riya@test.com", "rightpass1")   # even the right password
    assert blocked.status_code == 429
    assert 0 < int(blocked.headers["Retry-After"]) <= 15 * 60


def test_successful_login_resets_the_counter(client):
    make_user("amit@test.com", "rightpass1", "customer")
    for _ in range(4):
        login(client, "amit@test.com", "wrong-pass")
    assert login(client, "amit@test.com", "rightpass1").status_code == 200
    for _ in range(4):                                         # counter started again
        assert login(client, "amit@test.com", "wrong-pass").status_code == 401


def test_lock_is_per_email(client):
    make_user("a@test.com", "rightpass1", "customer")
    make_user("b@test.com", "rightpass1", "customer")
    for _ in range(5):
        login(client, "a@test.com", "wrong-pass")
    assert login(client, "b@test.com", "rightpass1").status_code == 200


def test_unknown_email_also_counts(client):
    for _ in range(5):
        login(client, "ghost@test.com", "whatever1")
    assert login(client, "ghost@test.com", "whatever1").status_code == 429


def test_register_limit_per_ip(client):
    for i in range(10):
        response = client.post("/auth/register",
                               json={"name": "U", "email": f"u{i}@t.com", "password": "password1"})
        assert response.status_code == 201
    response = client.post("/auth/register",
                           json={"name": "U", "email": "u99@t.com", "password": "password1"})
    assert response.status_code == 429


def test_redis_down_fails_open(client, monkeypatch):
    import redis
    monkeypatch.setattr(rate_limit, "_client", redis.Redis(port=1, socket_timeout=0.2))
    make_user("c@test.com", "rightpass1", "customer")
    for _ in range(8):
        login(client, "c@test.com", "wrong-pass")
    assert login(client, "c@test.com", "rightpass1").status_code == 200   # not locked
