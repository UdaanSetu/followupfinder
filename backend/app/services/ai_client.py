"""Pooled HTTP client for communicating with the standalone FollowUpFinder AI service."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.logging_config import get_correlation_id, get_flow_context
from app.core.tracing import inject_trace_headers, sanitize_headers, sanitize_payload, trace_dependency
from app.services.exceptions import BadRequestError, ExternalServiceError

_HEALTH_CACHE_TTL_SECONDS = 5.0


class AIClient:
    """Async client for the AI extraction microservice using a pooled HTTP client."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: httpx.AsyncClient | None = None
        self._cached_health: dict[str, Any] | None = None
        self._cached_health_at: float = 0.0

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=self.settings.ai_service_timeout_seconds,
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    def _trace_headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        cid = get_correlation_id()
        flow_id, flow_step = get_flow_context()
        if cid:
            headers["X-Correlation-ID"] = cid
            headers["X-Request-ID"] = cid
        if flow_id:
            headers["X-Flow-ID"] = flow_id
        if flow_step:
            headers["X-Flow-Step"] = flow_step
        if self.settings.ai_internal_api_key:
            headers["X-AI-API-Key"] = self.settings.ai_internal_api_key
        return inject_trace_headers(headers)

    async def health(self) -> dict[str, Any]:
        now = time.monotonic()
        if self._cached_health is not None and (now - self._cached_health_at) < _HEALTH_CACHE_TTL_SECONDS:
            return self._cached_health

        url = f"{self.settings.ai_service_url}/health"
        try:
            response = await self._get_client().get(
                url, timeout=5.0, headers=self._trace_headers()
            )
            data = response.json()
        except Exception as exc:
            data = {"status": "unreachable", "detail": str(exc)}

        self._cached_health = data
        self._cached_health_at = now
        return data

    async def extract(self, text: str) -> dict[str, Any]:
        url = f"{self.settings.ai_service_url}/extract"
        outgoing_headers = self._trace_headers()
        flow_id, flow_step = get_flow_context()
        preview = text[:300] + ("..." if len(text) > 300 else "")
        with trace_dependency(
            f"HTTP POST {url}",
            correlation_id=get_correlation_id(),
            attributes={
                "http.method": "POST",
                "http.url": url,
                "http.request.headers": sanitize_headers(outgoing_headers),
                "http.request.payload": preview,
                "flow.id": flow_id,
                "flow.step": flow_step,
            },
        ) as span:
            started = time.perf_counter()
            try:
                response = await self._get_client().post(
                    url, json={"text": text}, headers=outgoing_headers
                )
            except httpx.TimeoutException as exc:
                span.set_attribute("duration_ms", round((time.perf_counter() - started) * 1000, 2))
                raise ExternalServiceError(
                    f"AI service timed out after {self.settings.ai_service_timeout_seconds:.0f}s while processing on CPU."
                ) from exc
            except httpx.RequestError as exc:
                span.set_attribute("duration_ms", round((time.perf_counter() - started) * 1000, 2))
                raise ExternalServiceError(
                    f"AI service is unreachable at {self.settings.ai_service_url}: {exc}"
                ) from exc

            span.set_attribute("duration_ms", round((time.perf_counter() - started) * 1000, 2))
            span.set_attribute("http.status_code", response.status_code)
            span.set_attribute(
                "http.response.payload",
                sanitize_payload(response.content, response.headers.get("content-type")),
            )
            if response.status_code == 422:
                detail = response.json().get("detail", "Invalid text for AI extraction")
                raise BadRequestError(str(detail))
            if response.status_code >= 400:
                raise ExternalServiceError(f"AI service returned error {response.status_code}")

            data = response.json()
            if not isinstance(data, dict):
                raise ExternalServiceError("AI service returned non-object JSON payload")
            return data


shared_ai_client = AIClient()
