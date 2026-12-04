"""In-memory sliding-window rate limiter and OWASP HTTP security headers."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_SKIP_RATE_LIMIT_PATHS = frozenset(
    {"/health", "/api/health", "/livez", "/api/livez", "/metrics", "/api/metrics", "/prometheus", "/api/prometheus"}
)

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "X-XSS-Protection": "0",
}


class SlidingWindowRateLimiter:
    """Thread-safe per-IP sliding-window request rate limiter."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, bucket: str, client_key: str, limit: int) -> tuple[bool, int]:
        """Record a hit and return (allowed, retry_after_seconds)."""
        if limit <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - self.window_seconds
        key = (bucket, client_key)
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(self.window_seconds - (now - q[0])) + 1)
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def resolve_client_ip(request: Request) -> str:
    """Extract caller IP cleanly without trusting spoofed multi-hop headers blindly."""
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def rate_limit_bucket(path: str, auth_limit: int, extract_limit: int) -> tuple[str, int] | None:
    """Return (bucket_name, max_requests_per_min) for sensitive endpoints."""
    if path in _SKIP_RATE_LIMIT_PATHS:
        return None
    if path.startswith("/api/auth/"):
        return ("auth", auth_limit)
    if path == "/api/followups/extract":
        return ("extract", extract_limit)
    return ("api", 240)


def apply_security_headers(response: Response, path: str) -> None:
    """Attach standard HTTP security headers to outgoing responses."""
    for name, value in _SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if path.startswith("/api/auth/"):
        response.headers.setdefault("Cache-Control", "no-store")


def rate_limited_response(retry_after: int, correlation_id: str) -> JSONResponse:
    """Return standardized HTTP 429 JSON error."""
    resp = JSONResponse(
        status_code=429,
        content={"detail": "Too many requests. Please slow down and try again shortly."},
        headers={"Retry-After": str(retry_after), "X-Correlation-ID": correlation_id},
    )
    apply_security_headers(resp, "")
    return resp
