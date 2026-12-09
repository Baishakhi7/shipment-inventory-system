from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app import rate_limit
from app.dependencies import get_current_user, get_db, require_admin
from app.models.user import User
from app.schemas.user import (
    CreateUserRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.security import (
    ACCESS_TOKEN_MINUTES,
    DUMMY_HASH,
    create_access_token,
    hash_password,
    verify_password,
)


router = APIRouter(prefix="/auth", tags=["Auth"])


# LIMITS
#  login:    5 FAILED attempts per email per IP, then locked for 15 minutes
#            (a correct password resets the counter)
#  register: 10 sign-ups per IP per hour
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 15 * 60
REGISTER_LIMIT = 10
REGISTER_WINDOW_SECONDS = 60 * 60


def create_user(db: Session, name: str, email: str, password: str, role: str) -> User:
    email = email.strip().lower()

    if db.query(User).filter(User.email == email).first() is not None:
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        name=name.strip(),
        email=email,
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ============================================================
# REGISTER (public) - always a customer
# ============================================================
# A visitor can never make themselves staff or admin. Only an
# admin can do that, through POST /auth/users below.

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(data: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    rate_limit.hit(
        "register", rate_limit.client_ip(request),
        REGISTER_LIMIT, REGISTER_WINDOW_SECONDS,
        "Too many sign-ups from this network, please try again later",
    )
    return create_user(db, data.name, data.email, data.password, "customer")


# ============================================================
# LOGIN (public) - returns a JWT
# ============================================================
# Uses the standard OAuth2 "form" format (username + password).
# That's what makes the "Authorize" button in Swagger work.
# "username" is the email.

@router.post("/login", response_model=TokenResponse)
def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    email = form.username.strip().lower()

    # Brute-force protection: too many wrong passwords -> locked for a while
    attempt_key = f"{rate_limit.client_ip(request)}:{email}"
    rate_limit.check_blocked(
        "login", attempt_key, LOGIN_MAX_FAILURES,
        "Too many failed login attempts. Please try again in a few minutes.",
    )

    user = db.query(User).filter(User.email == email).first()

    if user is None:
        # Still do a (fake) password check so this takes the same time
        # as a real one - attackers can't discover which emails exist
        verify_password(form.password, DUMMY_HASH)
        rate_limit.record_failure("login", attempt_key, LOGIN_LOCK_SECONDS)
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    if not verify_password(form.password, user.password_hash):
        # Same message on purpose - don't reveal WHICH part was wrong
        rate_limit.record_failure("login", attempt_key, LOGIN_LOCK_SECONDS)
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    rate_limit.reset("login", attempt_key)

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    return TokenResponse(
        access_token=create_access_token(user),
        expires_in=ACCESS_TOKEN_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


# ============================================================
# WHO AM I (any logged-in user)
# ============================================================

@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return user


# ============================================================
# USER MANAGEMENT (admin only)
# ============================================================

@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def admin_create_user(
    data: CreateUserRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    return create_user(db, data.name, data.email, data.password, data.role)


@router.get("/users", response_model=List[UserResponse])
def list_users(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    return db.query(User).order_by(User.id).all()


@router.patch("/users/{user_id}/active", response_model=UserResponse)
def set_user_active(
    user_id: int,
    active: bool,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=409, detail="You cannot disable your own account")

    user.is_active = active
    db.commit()
    db.refresh(user)
    return user
