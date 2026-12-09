"""
Passwords and tokens.

PASSWORD HASHING (PBKDF2-SHA256)
  We never store the password itself. We store:
     pbkdf2_sha256$<iterations>$<salt>$<hash>
  - salt: random bytes, different for every user, so two people with
    the same password get completely different hashes, and pre-built
    "rainbow tables" of common passwords are useless.
  - iterations: the hash is repeated hundreds of thousands of times.
    That makes each guess slow for an attacker (but still fast enough
    for one login).
  To check a login we hash the typed password with the SAME salt and
  iterations, and compare. compare_digest compares in constant time,
  so an attacker can't learn anything from how long the check takes.

JWT (JSON Web Token)
  After login we give the user a token: three base64 parts
     header.payload.signature
  The payload holds who they are (id, name, role) and when it expires.
  The signature is made with JWT_SECRET. Anyone can READ a token, but
  nobody can CHANGE it (e.g. role "customer" -> "admin") without the
  secret, because the signature would no longer match.
  Other services check the signature with the same secret, so they
  don't need to call this service on every request.
"""
import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt


# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------

JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET:
    # Fail fast: never run with a missing or made-up secret
    raise RuntimeError("JWT_SECRET environment variable is not set")

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "shiptrack-auth"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "60"))

# OWASP recommends 600,000 for PBKDF2-SHA256. Tests lower it for speed.
PBKDF2_ITERATIONS = int(os.getenv("PBKDF2_ITERATIONS", "600000"))


# ------------------------------------------------------------
# Passwords
# ------------------------------------------------------------

def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt, PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_b64, hash_b64 = stored.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False

    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        base64.b64decode(salt_b64),
        int(iterations),
    )
    return hmac.compare_digest(digest, base64.b64decode(hash_b64))


# A real hash of a random password. Used to spend the same time
# when the email doesn't exist, so attackers can't tell
# "wrong email" from "wrong password" by timing.
DUMMY_HASH = hash_password(secrets.token_hex(16))


# ------------------------------------------------------------
# Tokens
# ------------------------------------------------------------

def create_access_token(user) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),       # "subject" = who this token is about
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "iss": JWT_ISSUER,         # who issued it
        "iat": now,                # issued at
        "exp": now + timedelta(minutes=ACCESS_TOKEN_MINUTES),  # expires
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Raises jwt.PyJWTError if the token is fake, changed or expired."""
    return jwt.decode(
        token,
        JWT_SECRET,
        algorithms=[JWT_ALGORITHM],   # only accept the algorithm WE use
        issuer=JWT_ISSUER,
        options={"require": ["exp", "sub", "role"]},
    )
