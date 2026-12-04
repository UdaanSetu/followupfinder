"""Authentication service for local accounts, JWTs, and Google OAuth 2.0."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

import httpx
from bson import ObjectId

from app.core.config import Settings, get_settings
from app.core.logging_config import get_correlation_id
from app.core.security import (
    AuthenticationError,
    create_access_token,
    create_oauth_state_token,
    hash_password,
    verify_oauth_state_token,
    verify_password,
)
from app.core.tracing import trace_dependency
from app.models.user import serialize_user
from app.repositories.user_repository import DuplicateEmailError, UserRepository
from app.schemas.user import UserLoginRequest, UserRegisterRequest
from app.services.exceptions import (
    BadRequestError,
    ConflictError,
    ExternalServiceError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)


class AuthService:
    def __init__(self, user_repo: UserRepository, settings: Settings | None = None) -> None:
        self.user_repo = user_repo
        self.settings = settings or get_settings()

    def get_providers(self) -> dict[str, bool]:
        return {
            "google_enabled": bool(
                self.settings.google_client_id and self.settings.google_client_secret
            ),
            "public_signup_enabled": self.settings.allow_public_signup,
        }

    async def register(self, payload: UserRegisterRequest) -> dict:
        if not self.settings.allow_public_signup:
            raise ForbiddenError(
                "Public email registration is disabled. Please sign in with Google."
            )
        password_hash = hash_password(payload.password)
        try:
            user_doc = await self.user_repo.create(
                name=payload.name,
                email=payload.email,
                password_hash=password_hash,
                auth_provider="local",
            )
        except DuplicateEmailError as exc:
            raise ConflictError(str(exc)) from exc
        return serialize_user(user_doc)

    async def login(self, payload: UserLoginRequest) -> dict:
        user_doc = await self.user_repo.get_by_email(payload.email)
        if not user_doc:
            raise UnauthorizedError("Invalid email or password.")
        if not user_doc.get("password_hash"):
            raise UnauthorizedError("This account uses Google Sign-In. Please continue with Google.")
        if not verify_password(payload.password, user_doc.get("password_hash", "")):
            raise UnauthorizedError("Invalid email or password.")
        if not user_doc.get("is_active", True):
            raise UnauthorizedError("User account is inactive.")

        token = create_access_token(
            str(user_doc["_id"]),
            extra_claims={"email": user_doc["email"]},
            settings=self.settings,
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": serialize_user(user_doc),
        }

    async def get_profile(self, user_id: ObjectId) -> dict:
        user_doc = await self.user_repo.get_by_id(user_id)
        if not user_doc:
            raise NotFoundError("User not found.")
        return serialize_user(user_doc)

    @staticmethod
    def _sanitize_mobile_redirect(mobile_redirect: str | None) -> str | None:
        if not mobile_redirect:
            return None
        cleaned = mobile_redirect.strip()
        if cleaned.startswith(("followupfinder://", "exp://")):
            return cleaned
        return None

    def build_google_authorize_url(
        self,
        platform: str = "web",
        mobile_redirect: str | None = None,
    ) -> str:
        if not self.settings.google_client_id or not self.settings.google_client_secret:
            raise BadRequestError(
                "Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET."
            )
        target = "mobile" if platform == "mobile" else "web"
        safe_mobile_redirect = (
            self._sanitize_mobile_redirect(mobile_redirect) if target == "mobile" else None
        )
        state = create_oauth_state_token(
            redirect_target=target,
            mobile_redirect=safe_mobile_redirect,
            settings=self.settings,
        )
        params = urlencode(
            {
                "client_id": self.settings.google_client_id,
                "redirect_uri": self.settings.google_redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "access_type": "online",
                "prompt": "select_account",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"

    async def fetch_google_userinfo(self, code: str) -> dict[str, Any]:
        """Exchange an authorization code for tokens and return Google's OpenID userinfo."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                with trace_dependency(
                    "HTTP POST https://oauth2.googleapis.com/token",
                    correlation_id=get_correlation_id(),
                    attributes={"http.method": "POST", "http.url": "https://oauth2.googleapis.com/token"},
                ) as token_span:
                    token_resp = await client.post(
                        "https://oauth2.googleapis.com/token",
                        data={
                            "code": code,
                            "client_id": self.settings.google_client_id,
                            "client_secret": self.settings.google_client_secret,
                            "redirect_uri": self.settings.google_redirect_uri,
                            "grant_type": "authorization_code",
                        },
                    )
                    token_span.set_attribute("http.status_code", token_resp.status_code)
                    if token_resp.status_code >= 400:
                        raise UnauthorizedError("Google OAuth authorization code exchange failed.")
                    google_access_token = token_resp.json().get("access_token")
                    if not google_access_token:
                        raise UnauthorizedError("Google OAuth response did not include an access token.")

                with trace_dependency(
                    "HTTP GET https://openidconnect.googleapis.com/v1/userinfo",
                    correlation_id=get_correlation_id(),
                    attributes={
                        "http.method": "GET",
                        "http.url": "https://openidconnect.googleapis.com/v1/userinfo",
                    },
                ) as userinfo_span:
                    info_resp = await client.get(
                        "https://openidconnect.googleapis.com/v1/userinfo",
                        headers={"Authorization": f"Bearer {google_access_token}"},
                    )
                    userinfo_span.set_attribute("http.status_code", info_resp.status_code)
                    if info_resp.status_code >= 400:
                        raise UnauthorizedError("Could not fetch Google user profile.")
                    return info_resp.json()
        except httpx.RequestError as exc:
            raise ExternalServiceError(f"Could not reach Google OAuth endpoints: {exc}") from exc

    async def authenticate_google_callback(self, code: str, state: str) -> dict[str, Any]:
        if not self.settings.google_client_id or not self.settings.google_client_secret:
            raise BadRequestError("Google OAuth is not configured.")
        try:
            state_payload = verify_oauth_state_token(state, settings=self.settings)
        except AuthenticationError as exc:
            raise UnauthorizedError(str(exc)) from exc

        profile = await self.fetch_google_userinfo(code)
        email = str(profile.get("email") or "").strip().lower()
        email_verified = bool(profile.get("email_verified"))
        subject = str(profile.get("sub") or "").strip()
        name = str(profile.get("name") or email.split("@")[0] or "Google User").strip()

        if not email or not email_verified or not subject:
            raise UnauthorizedError("Google account must have a verified email address.")

        user_doc = await self.user_repo.get_by_email(email)
        if user_doc is None:
            user_doc = await self.user_repo.create(
                name=name,
                email=email,
                password_hash=None,
                auth_provider="google",
                oauth_subject=subject,
            )
        else:
            if not user_doc.get("is_active", True):
                raise UnauthorizedError("User account is inactive.")
            if user_doc.get("oauth_subject") != subject:
                updated = await self.user_repo.link_oauth_provider(user_doc["_id"], "google", subject)
                if updated:
                    user_doc = updated

        token = create_access_token(
            str(user_doc["_id"]),
            extra_claims={"email": user_doc["email"]},
            settings=self.settings,
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": serialize_user(user_doc),
            "target": state_payload.get("target", "web"),
            "mobile_redirect": self._sanitize_mobile_redirect(
                state_payload.get("mobile_redirect")
            ),
        }
