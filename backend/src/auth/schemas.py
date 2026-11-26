"""Authentication, password lifecycle, and scoped API key schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from core.schemas.base import ORMBaseSchema

ApiKeyScope = Literal["links:read", "links:write", "analytics:read"]


class RegisterRequest(BaseModel):
    """User registration payload."""

    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    """User sign-in payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    """Authenticated password update payload."""

    current_password: str | None = Field(default=None, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class ForgotPasswordRequest(BaseModel):
    """Password reset request payload."""

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Single-use password reset completion payload."""

    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)


class CreateApiKeyRequest(BaseModel):
    """Scoped personal API key creation payload."""

    name: str = Field(min_length=2, max_length=100)
    scopes: list[ApiKeyScope] = Field(min_length=1, max_length=3)
    expires_in_days: int | None = Field(default=None, ge=1, le=365)


class ApiKeyResponse(ORMBaseSchema):
    """Sanitized API key metadata (never includes raw secret)."""

    id: int
    name: str
    key_prefix: str
    scopes: list[str]
    last_used_at: datetime | None
    expires_at: datetime | None
    revoked: bool
    created_at: datetime


class CreatedApiKeyResponse(BaseModel):
    """One-time API key creation response returning raw key once."""

    api_key: ApiKeyResponse
    raw_key: str


class AuthProvidersResponse(BaseModel):
    """Enabled social/OAuth login providers reported to the frontend."""

    google_enabled: bool = False


class UserProfileResponse(ORMBaseSchema):
    """Sanitized user profile returned to authenticated callers."""

    id: int
    email: str
    full_name: str | None = None
    auth_provider: str = "local"
    google_linked: bool = False
    has_password: bool = True
    is_admin: bool = False
    created_at: datetime
