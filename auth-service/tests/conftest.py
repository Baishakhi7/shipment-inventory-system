import os
import pathlib
import sys

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_auth.db")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("PBKDF2_ITERATIONS", "1000")   # fast hashing for tests
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402
from app.security import hash_password  # noqa: E402


@pytest.fixture(autouse=True)
def clear_rate_limits():
    """Each test starts with no rate-limit counters (when Redis is used)."""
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


@pytest.fixture
def client():
    return TestClient(app)


def make_user(email, password, role, active=True):
    db = SessionLocal()
    db.add(User(name=role.title(), email=email, password_hash=hash_password(password),
                role=role, is_active=active))
    db.commit()
    db.close()


def login(client, email, password):
    return client.post("/auth/login", data={"username": email, "password": password})


def auth_header(client, email, password):
    token = login(client, email, password).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(client):
    make_user("admin@test.com", "adminpass1", "admin")
    return auth_header(client, "admin@test.com", "adminpass1")
