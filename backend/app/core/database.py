"""MongoDB asynchronous client lifecycle, correlation command logging, and DB dependency."""

from __future__ import annotations

import logging
import time
from threading import Lock
from typing import Any

import certifi
from opentelemetry import context as otel_context
from opentelemetry import trace as otel_trace
from opentelemetry.trace import SpanKind, Status, StatusCode
from pymongo import AsyncMongoClient, monitoring
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.core.logging_config import get_correlation_id, get_flow_context
from app.core.tracing import get_tracer, sanitize_mongo_command

mongo_logger = logging.getLogger("app.mongodb")

_IGNORED_COMMANDS = frozenset({"ping", "hello", "isMaster", "ismaster", "saslStart", "saslContinue", "endSessions"})


class MongoCorrelationListener(monitoring.CommandListener):
    """Logs MongoDB commands and emits child OpenTelemetry dependency spans."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._pending: dict[int, tuple[str | None, str | None, str | None, str | None, str, Any, int]] = {}

    def started(self, event: monitoring.CommandStartedEvent) -> None:
        if event.command_name in _IGNORED_COMMANDS:
            return
        collection = event.command.get(event.command_name)
        coll_name = collection if isinstance(collection, str) else None
        cid = get_correlation_id()
        flow_id, flow_step = get_flow_context()
        cmd_summary = sanitize_mongo_command(event.command_name, event.command)
        parent_ctx = otel_context.get_current()
        with self._lock:
            self._pending[event.request_id] = (
                cid,
                flow_id,
                flow_step,
                coll_name,
                cmd_summary,
                parent_ctx,
                time.time_ns(),
            )

    def _emit_mongo_span(
        self,
        *,
        command_name: str,
        coll_name: str | None,
        cmd_summary: str,
        cid: str | None,
        flow_id: str | None,
        flow_step: str | None,
        parent_ctx: Any,
        start_ns: int,
        duration_ms: float,
        error_msg: str | None = None,
    ) -> None:
        parent_span_ctx = otel_trace.get_current_span(parent_ctx).get_span_context()
        has_active_parent = bool(parent_span_ctx is not None and parent_span_ctx.is_valid)
        if not error_msg and not cid and not has_active_parent:
            return
        tracer = get_tracer("followupfinder.mongodb")
        span_name = f"MongoDB {command_name} {coll_name or ''}".strip()
        span = tracer.start_span(
            span_name,
            context=parent_ctx,
            kind=SpanKind.CLIENT,
            start_time=start_ns,
        )
        span.set_attribute("db.system", "mongodb")
        span.set_attribute("db.operation", command_name)
        if coll_name:
            span.set_attribute("db.mongodb.collection", coll_name)
        if cmd_summary:
            span.set_attribute("db.mongodb.command_summary", cmd_summary)
        span.set_attribute("db.duration_ms", duration_ms)
        if cid:
            span.set_attribute("correlation.id", cid)
        if flow_id:
            span.set_attribute("flow.id", flow_id)
        if flow_step:
            span.set_attribute("flow.step", flow_step)
        if error_msg:
            span.set_attribute("error.message", error_msg)
            span.set_status(Status(StatusCode.ERROR, error_msg))
        span.end(end_time=time.time_ns())

    def succeeded(self, event: monitoring.CommandSucceededEvent) -> None:
        if event.command_name in _IGNORED_COMMANDS:
            return
        with self._lock:
            cid, flow_id, flow_step, coll_name, cmd_summary, parent_ctx, start_ns = self._pending.pop(
                event.request_id, (None, None, None, None, "", None, time.time_ns())
            )
        active_cid = cid or get_correlation_id()
        duration_ms = round(event.duration_micros / 1000.0, 2)
        self._emit_mongo_span(
            command_name=event.command_name,
            coll_name=coll_name,
            cmd_summary=cmd_summary,
            cid=active_cid,
            flow_id=flow_id,
            flow_step=flow_step,
            parent_ctx=parent_ctx,
            start_ns=start_ns,
            duration_ms=duration_ms,
        )
        mongo_logger.info(
            "mongo_command",
            extra={
                "correlation_id": active_cid,
                "flow_id": flow_id,
                "flow_step": flow_step,
                "mongo_command": event.command_name,
                "collection": coll_name,
                "duration_ms": duration_ms,
                "status": "ok",
            },
        )

    def failed(self, event: monitoring.CommandFailedEvent) -> None:
        if event.command_name in _IGNORED_COMMANDS:
            return
        with self._lock:
            cid, flow_id, flow_step, coll_name, cmd_summary, parent_ctx, start_ns = self._pending.pop(
                event.request_id, (None, None, None, None, "", None, time.time_ns())
            )
        active_cid = cid or get_correlation_id()
        duration_ms = round(event.duration_micros / 1000.0, 2)
        error_msg = str(getattr(event, "failure", "") or "mongo command failed")
        self._emit_mongo_span(
            command_name=event.command_name,
            coll_name=coll_name,
            cmd_summary=cmd_summary,
            cid=active_cid,
            flow_id=flow_id,
            flow_step=flow_step,
            parent_ctx=parent_ctx,
            start_ns=start_ns,
            duration_ms=duration_ms,
            error_msg=error_msg,
        )
        mongo_logger.warning(
            "mongo_command_failed",
            extra={
                "correlation_id": active_cid,
                "flow_id": flow_id,
                "flow_step": flow_step,
                "mongo_command": event.command_name,
                "collection": coll_name,
                "duration_ms": duration_ms,
                "status": "error",
                "error_detail": error_msg,
            },
        )


class MongoManager:
    """Holds the shared AsyncMongoClient and database handle for the FastAPI app."""

    def __init__(self) -> None:
        self.client: AsyncMongoClient | None = None
        self.database: AsyncDatabase | None = None

    async def connect(self, settings: Settings | None = None) -> AsyncDatabase:
        cfg = settings or get_settings()
        if not cfg.mongodb_uri:
            raise RuntimeError("MONGODB_URI environment variable is not configured.")
        client_kwargs: dict[str, object] = {
            "maxPoolSize": 20,
            "minPoolSize": 2,
            "serverSelectionTimeoutMS": 5_000,
            "connectTimeoutMS": 5_000,
            "event_listeners": [MongoCorrelationListener()],
        }
        lower_uri = cfg.mongodb_uri.lower()
        if lower_uri.startswith("mongodb+srv://") or "tls=true" in lower_uri or "ssl=true" in lower_uri:
            client_kwargs["tlsCAFile"] = certifi.where()

        client = AsyncMongoClient(cfg.mongodb_uri, **client_kwargs)
        try:
            await client.admin.command("ping")
        except Exception:
            await client.close()
            raise
        self.client = client
        self.database = client[cfg.mongodb_database]
        return self.database

    async def close(self) -> None:
        if self.client is not None:
            await self.client.close()
            self.client = None
            self.database = None

    async def ping(self) -> bool:
        if self.client is None:
            return False
        try:
            await self.client.admin.command("ping")
            return True
        except Exception:
            return False


mongo_manager = MongoManager()


def get_database() -> AsyncDatabase:
    """FastAPI dependency returning the active AsyncDatabase instance."""
    if mongo_manager.database is None:
        raise RuntimeError("Database connection has not been initialized.")
    return mongo_manager.database
