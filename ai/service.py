"""CPU-first HTTP service for FollowUpFinder AI extraction."""

from __future__ import annotations

import hmac
import inspect
import json
import os
import resource
import sys
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ai.inference import extract_followup
from ai.inference.model_loader import load_model

try:
    from opentelemetry import trace as otel_trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.trace import SpanKind, Status, StatusCode
    from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

    _OTEL_AVAILABLE = True
    _PROPAGATOR = TraceContextTextMapPropagator()
except ImportError:
    _OTEL_AVAILABLE = False
    _PROPAGATOR = None

_OTEL_PROVIDER = None

_START_TIME = time.time()
_EXTRACT_TOTAL = 0
_EXTRACT_ERRORS = 0
_EXTRACT_LATENCY_SUM = 0.0


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1)


def _process_stats() -> dict[str, Any]:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    cpu_seconds = round(float(usage.ru_utime + usage.ru_stime), 6)
    rss_bytes = int(usage.ru_maxrss * 1024)
    proc_status = Path("/proc/self/status")
    if proc_status.is_file():
        try:
            for line in proc_status.read_text().splitlines():
                if line.startswith("VmRSS:"):
                    rss_bytes = int(line.split()[1]) * 1024
                    break
        except Exception:
            pass
    return {
        "cpu_seconds_total": cpu_seconds,
        "memory_rss_bytes": rss_bytes,
        "memory_rss_mb": round(rss_bytes / (1024 * 1024), 2),
        "uptime_seconds": round(max(0.0, time.time() - _START_TIME), 3),
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the model before serving requests and configure optional OpenTelemetry."""
    global _OTEL_PROVIDER
    otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    if _OTEL_AVAILABLE and otlp_endpoint and _OTEL_PROVIDER is None:
        _OTEL_PROVIDER = TracerProvider(
            resource=Resource.create(
                {
                    "service.name": "followupfinder-ai",
                    "service.version": os.getenv("APP_BUILD_VERSION", "1.0.0"),
                }
            )
        )
        _OTEL_PROVIDER.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint, timeout=3.0))
        )
        otel_trace.set_tracer_provider(_OTEL_PROVIDER)

    _, _, device = load_model()
    app.state.model_loaded = True
    app.state.device = str(device)
    try:
        yield
    finally:
        app.state.model_loaded = False
        app.state.device = None
        if _OTEL_PROVIDER is not None:
            _OTEL_PROVIDER.shutdown()
            _OTEL_PROVIDER = None


app = FastAPI(
    title="FollowUpFinder AI",
    lifespan=lifespan,
    **({"telemetry": {"tracing": False}} if "telemetry" in inspect.signature(FastAPI.__init__).parameters else {}),
)


@app.middleware("http")
async def correlation_logging_middleware(request: Request, call_next):
    cid = (
        request.headers.get("X-Correlation-ID")
        or request.headers.get("X-Request-ID")
        or f"ff-ai-{uuid.uuid4().hex[:12]}"
    )
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Correlation-ID"] = cid
        return response
    finally:
        if request.url.path not in ("/metrics", "/prometheus"):
            trace_id_val = None
            if _OTEL_AVAILABLE:
                ctx = _PROPAGATOR.extract({k.lower(): v for k, v in request.headers.items()})
                span_ctx = otel_trace.get_current_span(ctx).get_span_context()
                if span_ctx is not None and span_ctx.is_valid:
                    trace_id_val = format(span_ctx.trace_id, "032x")
            log_line = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": "INFO" if status_code < 400 else "ERROR",
                "logger": "ai.service",
                "message": "ai_http_request",
                "correlation_id": cid,
                "flow_id": request.headers.get("X-Flow-ID"),
                "flow_step": request.headers.get("X-Flow-Step"),
                "trace_id": trace_id_val,
                "method": request.method,
                "path": request.url.path,
                "status": status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            }
            print(json.dumps(log_line), file=sys.stdout, flush=True)


@app.get("/health")
async def health(response: Response) -> dict[str, Any]:
    model_loaded = bool(getattr(app.state, "model_loaded", False))
    if not model_loaded:
        response.status_code = 503
    return {
        "status": "ok" if model_loaded else "starting",
        "model_loaded": model_loaded,
        "device": getattr(app.state, "device", None),
    }


@app.get("/info")
async def info() -> dict[str, Any]:
    return {
        "name": "FollowUpFinder AI",
        "version": os.getenv("APP_BUILD_VERSION", "1.0.0"),
        "model": "Qwen3-0.6B",
        "adapter": "LoRA Round3",
        "model_loaded": bool(getattr(app.state, "model_loaded", False)),
        "device": getattr(app.state, "device", None),
        "process": _process_stats(),
    }


@app.get("/metrics")
@app.get("/prometheus")
def metrics() -> Response:
    stats = _process_stats()
    loaded = 1 if getattr(app.state, "model_loaded", False) else 0
    version = os.getenv("APP_BUILD_VERSION", "1.0.0")
    lines = [
        "# HELP followupfinder_ai_info AI service metadata.",
        "# TYPE followupfinder_ai_info gauge",
        f'followupfinder_ai_info{{model="Qwen3-0.6B",adapter="LoRA Round3",version="{version}"}} 1',
        "# HELP followupfinder_ai_model_loaded Whether model weights are loaded (1=yes).",
        "# TYPE followupfinder_ai_model_loaded gauge",
        f"followupfinder_ai_model_loaded {loaded}",
        "# HELP process_cpu_seconds_total Total user and system CPU time in seconds.",
        "# TYPE process_cpu_seconds_total counter",
        f"process_cpu_seconds_total {stats['cpu_seconds_total']}",
        "# HELP process_resident_memory_bytes Resident memory size in bytes.",
        "# TYPE process_resident_memory_bytes gauge",
        f"process_resident_memory_bytes {stats['memory_rss_bytes']}",
        "# HELP followupfinder_ai_extract_requests_total Total /extract calls.",
        "# TYPE followupfinder_ai_extract_requests_total counter",
        f"followupfinder_ai_extract_requests_total {_EXTRACT_TOTAL}",
        "# HELP followupfinder_ai_extract_errors_total Failed /extract calls.",
        "# TYPE followupfinder_ai_extract_errors_total counter",
        f"followupfinder_ai_extract_errors_total {_EXTRACT_ERRORS}",
        "# HELP followupfinder_ai_extract_duration_seconds_sum Cumulative /extract latency.",
        "# TYPE followupfinder_ai_extract_duration_seconds_sum counter",
        f"followupfinder_ai_extract_duration_seconds_sum {_EXTRACT_LATENCY_SUM:.6f}",
    ]
    return Response(
        content="\n".join(lines) + "\n",
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


@app.post("/extract")
def extract(request: ExtractRequest, http_request: Request) -> dict[str, Any]:
    global _EXTRACT_TOTAL, _EXTRACT_ERRORS, _EXTRACT_LATENCY_SUM
    expected_key = os.getenv("AI_INTERNAL_API_KEY", "").strip()
    if expected_key:
        provided_key = http_request.headers.get("X-AI-API-Key", "")
        if not hmac.compare_digest(provided_key, expected_key):
            raise HTTPException(status_code=401, detail="Invalid internal AI API key")
    started = time.perf_counter()
    _EXTRACT_TOTAL += 1

    cid = http_request.headers.get("X-Correlation-ID") or http_request.headers.get("X-Request-ID")
    flow_id = http_request.headers.get("X-Flow-ID")
    flow_step = http_request.headers.get("X-Flow-Step")
    safe_headers = {
        k: ("***" if k.lower() in {"authorization", "cookie", "x-ai-api-key"} else v[:160])
        for k, v in http_request.headers.items()
    }
    if _OTEL_AVAILABLE:
        tracer = otel_trace.get_tracer("followupfinder.ai")
        parent_ctx = _PROPAGATOR.extract({k.lower(): v for k, v in http_request.headers.items()})
        with tracer.start_as_current_span(
            "AI POST /extract",
            context=parent_ctx,
            kind=SpanKind.SERVER,
        ) as span:
            span.set_attribute("ai.model", "Qwen3-0.6B")
            span.set_attribute("ai.adapter", "LoRA Round3")
            span.set_attribute("http.method", "POST")
            span.set_attribute("http.url", str(http_request.url))
            span.set_attribute("http.request.headers", json.dumps(safe_headers))
            span.set_attribute("http.request.payload", request.text[:500])
            if cid:
                span.set_attribute("correlation.id", cid)
            if flow_id:
                span.set_attribute("flow.id", flow_id)
            if flow_step:
                span.set_attribute("flow.step", flow_step)
            try:
                result = extract_followup(request.text)
                span.set_attribute("http.status_code", 200)
                span.set_attribute("http.response.payload", json.dumps(result)[:900])
                span.set_attribute("duration_ms", round((time.perf_counter() - started) * 1000, 2))
                return result
            except ValueError as exc:
                _EXTRACT_ERRORS += 1
                span.record_exception(exc)
                span.set_attribute("http.status_code", 422)
                span.set_attribute("error.message", str(exc))
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            except Exception as exc:
                _EXTRACT_ERRORS += 1
                span.record_exception(exc)
                span.set_attribute("http.status_code", 500)
                span.set_attribute("error.message", str(exc))
                span.set_status(Status(StatusCode.ERROR, str(exc)))
                raise
            finally:
                _EXTRACT_LATENCY_SUM += time.perf_counter() - started

    try:
        return extract_followup(request.text)
    except ValueError as exc:
        _EXTRACT_ERRORS += 1
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        _EXTRACT_ERRORS += 1
        raise
    finally:
        _EXTRACT_LATENCY_SUM += time.perf_counter() - started
