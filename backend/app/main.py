"""Main FastAPI application entry point for FollowUpFinder Backend."""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
import uuid
from contextlib import asynccontextmanager, nullcontext, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from opentelemetry import trace as otel_trace
from opentelemetry.trace import SpanKind, Status, StatusCode

from app.api import activities, contacts, dashboard, followups, health, notifications, search, users
from app.core.config import get_settings
from app.core.database import mongo_manager
from app.core.logging_config import (
    configure_logging,
    correlation_id_ctx,
    flow_id_ctx,
    flow_step_ctx,
)
from app.core.metrics import metrics_registry
from app.core.security_middleware import (
    SlidingWindowRateLimiter,
    apply_security_headers,
    rate_limit_bucket,
    rate_limited_response,
    resolve_client_ip,
)
from app.core.tracing import (
    configure_tracing,
    current_trace_id,
    extract_trace_context,
    get_tracer,
    sanitize_headers,
    sanitize_payload,
    shutdown_tracing,
)
from app.repositories.activity_repository import ActivityRepository
from app.repositories.contact_repository import ContactRepository
from app.repositories.followup_repository import FollowUpRepository
from app.repositories.user_repository import UserRepository
from app.services.ai_client import shared_ai_client
from app.services.exceptions import ServiceError
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


async def _reminder_scheduler_loop(interval_seconds: int) -> None:
    """Reconnect MongoDB if needed and periodically dispatch due follow-up reminders."""
    sleep_for = max(15, interval_seconds)
    while True:
        try:
            if mongo_manager.database is None:
                settings = get_settings()
                if settings.mongodb_uri:
                    await mongo_manager.connect(settings)
                    logger.info("MongoDB connection established via background reconnect.")
            if mongo_manager.database is not None:
                db = mongo_manager.database
                service = NotificationService(
                    user_repo=UserRepository(db),
                    followup_repo=FollowUpRepository(db),
                    contact_repo=ContactRepository(db),
                    activity_repo=ActivityRepository(db),
                )
                await service.process_due_reminders()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Background scheduler/DB reconnect iteration failed: %s", exc)
        await asyncio.sleep(15 if mongo_manager.database is None else sleep_for)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Configure tracing, connect MongoDB, start reminder scheduler, and flush on shutdown."""
    settings = get_settings()
    configure_tracing(
        settings.otel_service_name,
        settings.app_version,
        settings.otel_exporter_otlp_endpoint,
    )
    try:
        await mongo_manager.connect(settings)
    except RuntimeError:
        raise
    except Exception as exc:
        logger.error(
            "Initial MongoDB connection failed (%s). Service will stay alive and retry in background.",
            exc,
        )
    scheduler_task = asyncio.create_task(
        _reminder_scheduler_loop(settings.reminder_poll_interval_seconds)
    )
    try:
        yield
    finally:
        scheduler_task.cancel()
        with suppress(asyncio.CancelledError):
            await scheduler_task
        await shared_ai_client.close()
        await mongo_manager.close()
        shutdown_tracing()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Main FastAPI backend for FollowUpFinder with MongoDB persistence and AI review flow.",
        lifespan=lifespan,
        **({"telemetry": {"tracing": False}} if "telemetry" in inspect.signature(FastAPI.__init__).parameters else {}),
    )

    app.add_middleware(GZipMiddleware, minimum_size=500)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Correlation-ID", "X-Request-ID", "X-Trace-ID", "X-Flow-ID"],
    )
    rate_limiter = SlidingWindowRateLimiter(window_seconds=60)
    app.state.rate_limiter = rate_limiter

    @app.middleware("http")
    async def collect_prometheus_metrics(request: Request, call_next):
        cid = (
            request.headers.get("X-Correlation-ID")
            or request.headers.get("X-Request-ID")
            or f"ff-{uuid.uuid4().hex[:14]}"
        )
        flow_id = request.headers.get("X-Flow-ID")
        flow_step = request.headers.get("X-Flow-Step")
        token = correlation_id_ctx.set(cid)
        flow_token = flow_id_ctx.set(flow_id)
        step_token = flow_step_ctx.set(flow_step)
        metrics_registry.inc_in_progress()
        started = time.perf_counter()
        status_code = 500
        raw_path = request.url.path
        skip_trace = raw_path in (
            "/metrics",
            "/prometheus",
            "/api/metrics",
            "/api/prometheus",
            "/livez",
            "/api/livez",
            "/health",
            "/api/health",
        )
        payload_preview = ""
        if not skip_trace and request.method in ("POST", "PUT", "PATCH"):
            with suppress(Exception):
                body_bytes = await request.body()
                payload_preview = sanitize_payload(body_bytes, request.headers.get("content-type"))

        tracer = get_tracer("followupfinder.http")
        span_cm = (
            nullcontext(None)
            if skip_trace
            else tracer.start_as_current_span(
                f"{request.method} {raw_path}",
                context=extract_trace_context(request.headers),
                kind=SpanKind.SERVER,
            )
        )
        active_trace_id: str | None = None
        response_error_detail: str | None = None
        with span_cm as span:
            if span is not None:
                span.set_attribute("http.method", request.method)
                span.set_attribute("http.url", str(request.url))
                span.set_attribute("http.request.headers", sanitize_headers(request.headers))
                span.set_attribute("correlation.id", cid)
                if flow_id:
                    span.set_attribute("flow.id", flow_id)
                if flow_step:
                    span.set_attribute("flow.step", flow_step)
                if payload_preview:
                    span.set_attribute("http.request.payload", payload_preview)
                active_trace_id = current_trace_id()
            try:
                if settings.rate_limit_enabled:
                    bucket_info = rate_limit_bucket(
                        raw_path,
                        settings.auth_rate_limit_per_min,
                        settings.extract_rate_limit_per_min,
                    )
                    if bucket_info is not None:
                        bucket, limit = bucket_info
                        allowed, retry_after = rate_limiter.check(
                            bucket, resolve_client_ip(request), limit
                        )
                        if not allowed:
                            status_code = 429
                            if span is not None:
                                span.set_attribute("http.status_code", 429)
                                span.set_status(Status(StatusCode.ERROR, "rate_limited"))
                            return rate_limited_response(retry_after, cid)

                response = await call_next(request)
                status_code = response.status_code
                if span is not None:
                    span.set_attribute("http.status_code", status_code)
                    ctype = response.headers.get("content-type", "")
                    if "json" in ctype.lower() and hasattr(response, "body_iterator"):
                        chunks: list[bytes] = []
                        async for chunk in response.body_iterator:
                            chunks.append(chunk)
                        resp_bytes = b"".join(chunks)
                        resp_preview = sanitize_payload(resp_bytes, ctype)
                        if resp_preview:
                            span.set_attribute("http.response.payload", resp_preview)
                            if status_code >= 400:
                                response_error_detail = resp_preview
                        copied_headers = {
                            k: v for k, v in response.headers.items() if k.lower() != "content-length"
                        }
                        response = Response(
                            content=resp_bytes,
                            status_code=status_code,
                            headers=copied_headers,
                            media_type=response.media_type,
                        )
                    if status_code >= 400:
                        span.set_status(Status(StatusCode.ERROR, f"HTTP {status_code}"))
                response.headers["X-Correlation-ID"] = cid
                response.headers["X-Request-ID"] = cid
                if flow_id:
                    response.headers["X-Flow-ID"] = flow_id
                if active_trace_id:
                    response.headers["X-Trace-ID"] = active_trace_id
                apply_security_headers(response, raw_path)
                return response
            except Exception as exc:
                if span is not None:
                    span.record_exception(exc)
                    span.set_attribute("error.message", str(exc))
                    span.set_status(Status(StatusCode.ERROR, str(exc)))
                response_error_detail = str(exc)
                raise
            finally:
                elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
                route = request.scope.get("route")
                route_path = getattr(route, "path", raw_path)
                if span is not None:
                    span.update_name(f"{request.method} {route_path}")
                    span.set_attribute("http.route", route_path)
                    span.set_attribute("duration_ms", elapsed_ms)
                metrics_registry.observe_request(request.method, route_path, status_code, elapsed_ms / 1000.0)
                metrics_registry.dec_in_progress()
                if route_path not in ("/metrics", "/prometheus", "/api/metrics", "/api/prometheus"):
                    logger.info(
                        "http_request",
                        extra={
                            "correlation_id": cid,
                            "flow_id": flow_id,
                            "flow_step": flow_step,
                            "trace_id": active_trace_id,
                            "method": request.method,
                            "path": route_path,
                            "status": status_code,
                            "duration_ms": elapsed_ms,
                            "client_ip": request.client.host if request.client else None,
                            "error_detail": response_error_detail,
                        },
                    )
                correlation_id_ctx.reset(token)
                flow_id_ctx.reset(flow_token)
                flow_step_ctx.reset(step_token)

    @app.exception_handler(ServiceError)
    async def handle_service_error(_request: Request, exc: ServiceError) -> JSONResponse:
        span = otel_trace.get_current_span()
        if span is not None and span.is_recording():
            span.set_attribute("error.message", exc.message)
            span.set_status(Status(StatusCode.ERROR, exc.message))
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    app.include_router(health.router)
    app.include_router(users.router)
    app.include_router(contacts.router)
    app.include_router(followups.router)
    app.include_router(dashboard.router)
    app.include_router(activities.router)
    app.include_router(notifications.router)
    app.include_router(search.router)

    return app


app = create_app()
