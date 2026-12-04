"""Application configuration loaded exclusively from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _BACKEND_DIR.parent
load_dotenv(_REPO_ROOT / ".env", override=False)
load_dotenv(_BACKEND_DIR / ".env", override=False)


def _parse_csv(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_version: str
    environment: str
    mongodb_uri: str
    mongodb_database: str
    ai_service_url: str
    ai_service_timeout_seconds: float
    jwt_secret: str
    jwt_algorithm: str
    jwt_expire_minutes: int
    cors_origins: list[str]
    frontend_url: str
    allow_public_signup: bool
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str
    public_backend_url: str
    ntfy_base_url: str
    reminder_poll_interval_seconds: int
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from_email: str
    smtp_use_tls: bool
    ai_internal_api_key: str = ""
    rate_limit_enabled: bool = True
    auth_rate_limit_per_min: int = 20
    extract_rate_limit_per_min: int = 20
    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "followupfinder-backend"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            app_name=os.getenv("APP_NAME", "FollowUpFinder Backend"),
            app_version=os.getenv("APP_BUILD_VERSION", "1.0.0").strip() or "1.0.0",
            environment=os.getenv("ENVIRONMENT", "development"),
            mongodb_uri=os.getenv("MONGODB_URI", "").strip(),
            mongodb_database=os.getenv("MONGODB_DATABASE", "followupfinder").strip() or "followupfinder",
            ai_service_url=os.getenv("AI_SERVICE_URL", "http://localhost:8001").rstrip("/"),
            ai_service_timeout_seconds=float(os.getenv("AI_SERVICE_TIMEOUT_SECONDS", "90.0")),
            jwt_secret=os.getenv("JWT_SECRET", "").strip(),
            jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
            jwt_expire_minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "1440")),
            cors_origins=_parse_csv(
                os.getenv("CORS_ORIGINS"),
                [
                    "http://localhost:3000",
                    "http://127.0.0.1:3000",
                    "http://localhost:8081",
                    "http://127.0.0.1:8081",
                ],
            ),
            frontend_url=os.getenv("FRONTEND_URL", "http://localhost:3000").strip().rstrip("/"),
            allow_public_signup=os.getenv("ALLOW_PUBLIC_SIGNUP", "true").strip().lower()
            in ("1", "true", "yes"),
            google_client_id=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
            google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
            google_redirect_uri=os.getenv(
                "GOOGLE_REDIRECT_URI",
                "http://localhost:8002/api/auth/google/callback",
            ).strip(),
            ntfy_base_url=os.getenv("NTFY_BASE_URL", "https://ntfy.sh").rstrip("/"),
            public_backend_url=os.getenv("PUBLIC_BACKEND_URL", "").strip().rstrip("/"),
            reminder_poll_interval_seconds=int(os.getenv("REMINDER_POLL_INTERVAL_SECONDS", "60")),
            smtp_host=os.getenv("SMTP_HOST", "").strip(),
            smtp_port=int(os.getenv("SMTP_PORT", "587")),
            smtp_user=os.getenv("SMTP_USER", "").strip(),
            smtp_password=os.getenv("SMTP_PASSWORD", "").strip(),
            smtp_from_email=os.getenv("SMTP_FROM_EMAIL", "").strip(),
            smtp_use_tls=os.getenv("SMTP_USE_TLS", "true").strip().lower() in ("1", "true", "yes"),
            ai_internal_api_key=os.getenv("AI_INTERNAL_API_KEY", "").strip(),
            rate_limit_enabled=os.getenv("RATE_LIMIT_ENABLED", "true").strip().lower()
            in ("1", "true", "yes"),
            auth_rate_limit_per_min=int(os.getenv("AUTH_RATE_LIMIT_PER_MIN", "20")),
            extract_rate_limit_per_min=int(os.getenv("EXTRACT_RATE_LIMIT_PER_MIN", "20")),
            otel_exporter_otlp_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip(),
            otel_service_name=os.getenv("OTEL_SERVICE_NAME", "followupfinder-backend").strip()
            or "followupfinder-backend",
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings loaded from environment variables."""
    return Settings.from_env()
