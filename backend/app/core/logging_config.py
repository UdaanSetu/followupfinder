"""Structured JSON logging configuration with end-to-end correlation_id tracing."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

correlation_id_ctx: ContextVar[str | None] = ContextVar("correlation_id", default=None)
flow_id_ctx: ContextVar[str | None] = ContextVar("flow_id", default=None)
flow_step_ctx: ContextVar[str | None] = ContextVar("flow_step", default=None)


def get_correlation_id() -> str | None:
    """Return the active correlation ID for the current async execution context."""
    return correlation_id_ctx.get()


def get_flow_context() -> tuple[str | None, str | None]:
    """Return active (flow_id, flow_step) for multi-step UI workflows."""
    return flow_id_ctx.get(), flow_step_ctx.get()


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON for Kubernetes/Loki log ingestion."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        cid = getattr(record, "correlation_id", None) or correlation_id_ctx.get()
        if cid:
            payload["correlation_id"] = cid
            payload["request_id"] = cid
        flow_id = getattr(record, "flow_id", None) or flow_id_ctx.get()
        flow_step = getattr(record, "flow_step", None) or flow_step_ctx.get()
        if flow_id:
            payload["flow_id"] = flow_id
        if flow_step:
            payload["flow_step"] = flow_step
        trace_id = getattr(record, "trace_id", None)
        if trace_id:
            payload["trace_id"] = trace_id

        for field in (
            "method",
            "path",
            "status",
            "duration_ms",
            "client_ip",
            "mongo_command",
            "collection",
            "database",
            "error_detail",
        ):
            val = getattr(record, field, None)
            if val is not None:
                payload[field] = val

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root and application loggers to emit structured JSON to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    uvicorn_access = logging.getLogger("uvicorn.access")
    uvicorn_access.handlers = [handler]
    uvicorn_access.propagate = False
