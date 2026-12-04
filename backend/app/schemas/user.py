"""Authentication and user schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import NormalizedEmail


class UserRegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: NormalizedEmail
    password: str = Field(min_length=8, max_length=72)


class UserLoginRequest(BaseModel):
    email: NormalizedEmail
    password: str = Field(min_length=1, max_length=72)


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    auth_provider: str | None = "local"
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class AuthProvidersResponse(BaseModel):
    google_enabled: bool
    public_signup_enabled: bool
