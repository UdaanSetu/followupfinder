"""Password hashing and JWT authentication helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from jwt import InvalidTokenError

from app.core.config import Settings, get_settings


class AuthenticationError(ValueError):
    """Raised when an access token is invalid, expired, or misconfigured."""


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt with a fresh per-password salt."""
    if not plain_password:
        raise ValueError("Password cannot be empty")
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password must not exceed 72 bytes")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _require_jwt_secret(settings: Settings) -> str:
    if not settings.jwt_secret:
        raise RuntimeError("JWT_SECRET environment variable is not configured.")
    if len(settings.jwt_secret.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET must be at least 32 bytes for HS256.")
    return settings.jwt_secret


def create_access_token(
    subject: str,
    extra_claims: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> str:
    """Create a signed JWT access token for an authenticated user ID."""
    cfg = settings or get_settings()
    secret = _require_jwt_secret(cfg)
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=cfg.jwt_expire_minutes),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, secret, algorithm=cfg.jwt_algorithm)


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Decode and validate a signed JWT access token."""
    cfg = settings or get_settings()
    secret = _require_jwt_secret(cfg)
    try:
        payload = jwt.decode(token, secret, algorithms=[cfg.jwt_algorithm])
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or expired authentication token") from exc
    if not payload.get("sub"):
        raise AuthenticationError("Authentication token missing subject")
    return payload


def create_action_token(
    user_id: str,
    followup_id: str,
    action: str,
    expires_hours: int = 168,
    settings: Settings | None = None,
) -> str:
    """Create a signed JWT allowing 1-tap reminder acknowledgment from mobile/email."""
    cfg = settings or get_settings()
    secret = _require_jwt_secret(cfg)
    now = datetime.now(timezone.utc)
    payload = {
        "purpose": "notification_action",
        "sub": user_id,
        "fid": followup_id,
        "act": action,
        "iat": now,
        "exp": now + timedelta(hours=expires_hours),
    }
    return jwt.encode(payload, secret, algorithm=cfg.jwt_algorithm)


def decode_action_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Decode and validate a notification action token."""
    cfg = settings or get_settings()
    secret = _require_jwt_secret(cfg)
    try:
        payload = jwt.decode(token, secret, algorithms=[cfg.jwt_algorithm])
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or expired action token") from exc
    if payload.get("purpose") != "notification_action" or not payload.get("sub") or not payload.get("fid"):
        raise AuthenticationError("Invalid notification action token")
    return payload


def create_oauth_state_token(
    redirect_target: str = "web",
    mobile_redirect: str | None = None,
    settings: Settings | None = None,
) -> str:
    """Create a short-lived signed state JWT for OAuth CSRF protection."""
    cfg = settings or get_settings()
    secret = _require_jwt_secret(cfg)
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "purpose": "oauth_state",
        "target": "mobile" if redirect_target == "mobile" else "web",
        "iat": now,
        "exp": now + timedelta(minutes=10),
    }
    if mobile_redirect:
        payload["mobile_redirect"] = mobile_redirect
    return jwt.encode(payload, secret, algorithm=cfg.jwt_algorithm)


def verify_oauth_state_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Verify the signed OAuth state JWT returned by the identity provider."""
    cfg = settings or get_settings()
    secret = _require_jwt_secret(cfg)
    try:
        payload = jwt.decode(token, secret, algorithms=[cfg.jwt_algorithm])
    except InvalidTokenError as exc:
        raise AuthenticationError("Invalid or expired OAuth state") from exc
    if payload.get("purpose") != "oauth_state":
        raise AuthenticationError("Invalid OAuth state purpose")
    return payload
