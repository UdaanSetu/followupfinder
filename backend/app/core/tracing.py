"""OpenTelemetry distributed tracing helpers for Application Insights-style waterfall trees."""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterator, Mapping, Sequence

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import Decision, ParentBased, Sampler, SamplingResult
from opentelemetry.trace import Link, SpanKind, Status, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

_PROPAGATOR = TraceContextTextMapPropagator()
_PROVIDER: TracerProvider | None = None

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "jwt",
        "jwt_secret",
        "authorization",
        "cookie",
        "set-cookie",
        "code",
        "client_secret",
        "smtp_password",
        "mongodb_uri",
        "x-ai-api-key",
    }
)

_SKIPPED_SPAN_TOKENS = ("/metrics", "/prometheus", "/health", "/livez")


class _NoiseFilterSampler(Sampler):
    """Drops noisy kubelet/Prometheus probe traces while recording real API flows."""

    def should_sample(
        self,
        parent_context: Context | None,
        trace_id: int,
        name: str,
        kind: SpanKind | None = None,
        attributes: Mapping[str, Any] | None = None,
        links: Sequence[Link] | None = None,
    ) -> SamplingResult:
        parent_span = trace.get_current_span(parent_context)
        parent_ctx = parent_span.get_span_context() if parent_span is not None else None
        if parent_ctx is not None and parent_ctx.is_valid and not parent_ctx.trace_flags.sampled:
            return SamplingResult(Decision.DROP)
        lowered = name.lower()
        target = str(
            (attributes or {}).get("url.path")
            or (attributes or {}).get("http.target")
            or (attributes or {}).get("http.route")
            or ""
        ).lower()
        if any(tok in lowered or tok in target for tok in _SKIPPED_SPAN_TOKENS):
            return SamplingResult(Decision.DROP)
        return SamplingResult(Decision.RECORD_AND_SAMPLE)

    def get_description(self) -> str:
        return "FollowUpFinderNoiseFilterSampler"


def configure_tracing(service_name: str, service_version: str, otlp_endpoint: str) -> TracerProvider:
    """Initialize global OpenTelemetry TracerProvider, optionally exporting over OTLP HTTP."""
    global _PROVIDER
    if _PROVIDER is not None:
        return _PROVIDER

    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": service_name,
                "service.version": service_version,
            }
        ),
        sampler=ParentBased(root=_NoiseFilterSampler()),
    )
    if otlp_endpoint:
        exporter = OTLPSpanExporter(endpoint=otlp_endpoint, timeout=3.0)
        provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    _PROVIDER = provider
    return provider


def shutdown_tracing() -> None:
    """Flush pending spans cleanly without permanently disabling the global TracerProvider."""
    if _PROVIDER is not None:
        _PROVIDER.force_flush(timeout_millis=2000)


def get_tracer(name: str = "followupfinder") -> trace.Tracer:
    return trace.get_tracer(name)


def current_trace_id() -> str | None:
    """Return active 32-char hex W3C trace ID if a valid span is recording."""
    ctx = trace.get_current_span().get_span_context()
    if ctx is not None and ctx.is_valid:
        return format(ctx.trace_id, "032x")
    return None


def extract_trace_context(headers: Mapping[str, str]):
    """Extract incoming W3C traceparent/tracestate context from HTTP headers."""
    lowered = {k.lower(): v for k, v in headers.items()}
    return _PROPAGATOR.extract(carrier=lowered)


def inject_trace_headers(headers: dict[str, str]) -> dict[str, str]:
    """Inject W3C traceparent header into outgoing dependency HTTP headers."""
    _PROPAGATOR.inject(carrier=headers)
    return headers


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(k): ("***" if str(k).lower() in _SENSITIVE_KEYS else _redact_value(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item) for item in value[:20]]
    return value


def sanitize_headers(headers: Mapping[str, str]) -> str:
    """Serialize request/response headers with secrets redacted for trace inspection."""
    redacted: dict[str, str] = {}
    for key, val in headers.items():
        k_lower = key.lower()
        redacted[key] = "***" if k_lower in _SENSITIVE_KEYS else str(val)[:200]
    return json.dumps(redacted, ensure_ascii=False)


def sanitize_payload(raw_bytes: bytes, content_type: str | None = None, max_len: int = 1024) -> str:
    """Return a bounded, secret-redacted payload preview safe to attach to trace spans."""
    if not raw_bytes:
        return ""
    snippet = raw_bytes[: max_len * 2]
    try:
        text = snippet.decode("utf-8", errors="replace").strip()
    except Exception:
        return ""
    if not text:
        return ""
    if (content_type and "json" in content_type.lower()) or text.startswith(("{", "[")):
        try:
            parsed = json.loads(raw_bytes.decode("utf-8", errors="replace"))
            text = json.dumps(_redact_value(parsed), ensure_ascii=False)
        except Exception:
            pass
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def sanitize_mongo_command(command_name: str, command: Mapping[str, Any]) -> str:
    """Summarize MongoDB command details (filter/update/documents) safely for spans."""
    summary: dict[str, Any] = {"command": command_name}
    for key in ("filter", "query", "update", "sort", "limit"):
        if key in command and command[key] is not None:
            summary[key] = _redact_value(command[key])
    if "documents" in command and isinstance(command["documents"], list):
        summary["documents_count"] = len(command["documents"])
        if command["documents"]:
            summary["sample_doc"] = _redact_value(command["documents"][0])
    rendered = json.dumps(summary, default=str, ensure_ascii=False)
    return rendered[:700] + "..." if len(rendered) > 700 else rendered


@contextmanager
def trace_dependency(
    name: str,
    *,
    correlation_id: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> Iterator[trace.Span]:
    """Wrap an outbound HTTP/dependency call in a CLIENT span capturing errors."""
    tracer = get_tracer("followupfinder.dependencies")
    with tracer.start_as_current_span(name, kind=SpanKind.CLIENT) as span:
        if correlation_id:
            span.set_attribute("correlation.id", correlation_id)
        if attributes:
            for key, val in attributes.items():
                if val is not None:
                    span.set_attribute(key, val)
        try:
            yield span
        except Exception as exc:
            span.record_exception(exc)
            span.set_attribute("error.message", str(exc))
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            raise
