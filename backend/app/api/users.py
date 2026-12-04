"""Authentication and user profile API routes (local + Google OAuth 2.0)."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import RedirectResponse

from app.api.deps import get_auth_service, get_current_user
from app.core.config import get_settings
from app.models.user import serialize_user
from app.schemas.user import (
    AuthProvidersResponse,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth_service import AuthService
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Authentication & Users"])


@router.get("/api/auth/providers", response_model=AuthProvidersResponse)
async def get_auth_providers(
    auth_service: AuthService = Depends(get_auth_service),
) -> dict[str, bool]:
    return auth_service.get_providers()


@router.post("/api/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserRegisterRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> dict[str, Any]:
    return await auth_service.register(payload)


@router.post("/api/auth/login", response_model=TokenResponse)
async def login(
    payload: UserLoginRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> dict[str, Any]:
    return await auth_service.login(payload)


@router.get("/api/auth/google/login")
async def google_login(
    platform: str = Query(default="web"),
    mobile_redirect: str | None = Query(default=None),
    auth_service: AuthService = Depends(get_auth_service),
) -> RedirectResponse:
    url = auth_service.build_google_authorize_url(
        platform=platform,
        mobile_redirect=mobile_redirect,
    )
    return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)


@router.get("/api/auth/google/callback")
async def google_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    auth_service: AuthService = Depends(get_auth_service),
) -> RedirectResponse:
    settings = get_settings()
    redirect_base = settings.frontend_url
    if state:
        from app.core.security import AuthenticationError, verify_oauth_state_token

        try:
            state_payload = verify_oauth_state_token(state, settings=settings)
            if state_payload.get("target") == "mobile":
                redirect_base = (
                    AuthService._sanitize_mobile_redirect(state_payload.get("mobile_redirect"))
                    or "followupfinder://auth"
                )
        except AuthenticationError:
            pass

    if error:
        return RedirectResponse(
            url=f"{redirect_base}/#oauth_error={quote(error)}"
            if not redirect_base.startswith(("followupfinder://", "exp://"))
            else f"{redirect_base}#oauth_error={quote(error)}",
            status_code=status.HTTP_302_FOUND,
        )
    if not code or not state:
        err_suffix = f"#oauth_error={quote('Missing OAuth code or state')}"
        url = (
            f"{redirect_base}{err_suffix}"
            if redirect_base.startswith(("followupfinder://", "exp://"))
            else f"{redirect_base}/{err_suffix}"
        )
        return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)
    try:
        result = await auth_service.authenticate_google_callback(code=code, state=state)
    except ServiceError as exc:
        err_suffix = f"#oauth_error={quote(exc.message)}"
        url = (
            f"{redirect_base}{err_suffix}"
            if redirect_base.startswith(("followupfinder://", "exp://"))
            else f"{redirect_base}/{err_suffix}"
        )
        return RedirectResponse(url=url, status_code=status.HTTP_302_FOUND)

    if result.get("target") == "mobile":
        mobile_base = result.get("mobile_redirect") or "followupfinder://auth"
        return RedirectResponse(
            url=f"{mobile_base}#oauth_token={quote(result['access_token'])}",
            status_code=status.HTTP_302_FOUND,
        )

    # Pass token in URL fragment (#) so it is never sent in Referer headers or access logs
    return RedirectResponse(
        url=f"{redirect_base}/#oauth_token={quote(result['access_token'])}",
        status_code=status.HTTP_302_FOUND,
    )


@router.get("/api/auth/me", response_model=UserResponse)
@router.get("/api/users/me", response_model=UserResponse)
async def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return serialize_user(current_user)
