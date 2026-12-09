"""
Reusable "guards" for endpoints.

FastAPI dependencies run BEFORE the endpoint. If a guard raises an
error, the endpoint never runs - like a security guard at a door.
"""
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.user import User
from app.security import decode_access_token


# Reads "Authorization: Bearer <token>" from the request.
# tokenUrl also powers the "Authorize" button in Swagger (/docs).
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def unauthorized(detail: str) -> HTTPException:
    # 401 = "we don't know who you are"
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise unauthorized("Token has expired, please log in again")
    except jwt.PyJWTError:
        raise unauthorized("Invalid token")

    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise unauthorized("User no longer exists or is disabled")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    # 403 = "we know who you are, but you're not allowed"
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user
