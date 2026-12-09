"""
Checks the JWT on incoming requests.

This service never sees passwords. The Auth Service signs each token
with JWT_SECRET; here we only check that signature. If it matches,
we trust what the token says (user id, name, role) - no need to call
the Auth Service on every request. That keeps services independent
and fast.

  get_current_user  -> 401 if there's no valid token
  require_roles(..) -> 403 if the user's role isn't allowed
"""
import os

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel


JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET environment variable is not set")

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "shiptrack-auth"

# Where Swagger's "Authorize" button sends the email + password
AUTH_TOKEN_URL = os.getenv("AUTH_TOKEN_URL", "http://localhost:8002/auth/login")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=AUTH_TOKEN_URL)


class CurrentUser(BaseModel):
    id: str            # user id, or a service name like "shipment-service"
    role: str          # admin | staff | customer | service
    name: str | None = None
    email: str | None = None


def get_current_user(token: str = Depends(oauth2_scheme)) -> CurrentUser:
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={"require": ["exp", "sub", "role"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired, please log in again",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return CurrentUser(
        id=payload["sub"],
        role=payload["role"],
        name=payload.get("name"),
        email=payload.get("email"),
    )


def require_roles(*allowed_roles: str):
    """
    Usage:  user = Depends(require_roles("admin", "staff"))
    Builds a guard that only lets those roles through.
    """
    def guard(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to do this",
            )
        return user

    return guard


# ------------------------------------------------------------
# SERVICE-TO-SERVICE TOKEN
# ------------------------------------------------------------
# When this service calls the Inventory Service (reserve / release /
# fulfil stock) it isn't acting as a logged-in person. It sends its
# own short-lived token with role "service", so Inventory knows the
# call really comes from the Shipment Service.

from datetime import datetime, timedelta, timezone  # noqa: E402


def service_token() -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": "shipment-service",
            "role": "service",
            "iss": JWT_ISSUER,
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
