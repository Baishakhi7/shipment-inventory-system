from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# A simple email shape check: something@something.something
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterRequest(BaseModel):
    """Public sign-up. Always creates a CUSTOMER account."""
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class CreateUserRequest(RegisterRequest):
    """Admin-only. Admin chooses the role (e.g. a new warehouse staff member)."""
    role: Literal["admin", "staff", "customer"] = "staff"


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int          # seconds
    user: UserResponse
