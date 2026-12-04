/**
 * Lightweight browser OpenTelemetry (W3C traceparent + OTLP/HTTP JSON) helper
 * connecting UI actions -> Backend -> AI -> MongoDB into one Tempo waterfall tree.
 */

export interface TraceContext {
  traceId: string;
  spanId: string;
  traceparent: string;
}

export interface FrontendSpanPayload {
  name: string;
  traceId: string;
  spanId: string;
  parentSpanId?: string;
  startTimeUnixNano: string;
  endTimeUnixNano: string;
  statusCode: number;
  errorMessage?: string;
  attributes: Record<string, string | number | boolean>;
}

const SENSITIVE_KEYS = new Set([
  "password",
  "token",
  "access_token",
  "refresh_token",
  "secret",
  "authorization",
  "cookie",
  "code",
]);

let activeFlowId: string | null = null;
let popupOpenedAtMs: number | null = null;

function randomHex(byteLength: number): string {
  const bytes = new Uint8Array(byteLength);
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.getRandomValues === "function") {
    globalThis.crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256);
    }
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function startFlow(prefix = "flow"): string {
  activeFlowId = `${prefix}-${randomHex(6)}`;
  return activeFlowId;
}

export function getActiveFlowId(): string | null {
  return activeFlowId;
}

export function clearActiveFlow(): void {
  activeFlowId = null;
  popupOpenedAtMs = null;
}

export function markPopupOpened(): void {
  popupOpenedAtMs = Date.now();
}

export function consumePopupReviewDurationMs(): number | null {
  if (popupOpenedAtMs === null) return null;
  const elapsed = Math.max(0, Date.now() - popupOpenedAtMs);
  popupOpenedAtMs = null;
  return elapsed;
}

export function createTraceContext(): TraceContext {
  const traceId = randomHex(16);
  const spanId = randomHex(8);
  return {
    traceId,
    spanId,
    traceparent: `00-${traceId}-${spanId}-01`,
  };
}

export function toUnixNanoString(epochMs: number): string {
  return (BigInt(Math.max(0, Math.floor(epochMs))) * BigInt(1_000_000)).toString();
}

function redactObject(value: unknown): unknown {
  if (Array.isArray(value)) {
    return value.slice(0, 20).map(redactObject);
  }
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value)) {
      out[k] = SENSITIVE_KEYS.has(k.toLowerCase()) ? "***" : redactObject(v);
    }
    return out;
  }
  return value;
}

export function sanitizeBodyForTrace(bodyText: string | undefined | null, maxLen = 900): string {
  if (!bodyText) return "";
  const trimmed = bodyText.trim();
  if (!trimmed) return "";
  try {
    const parsed = JSON.parse(trimmed);
    const safe = JSON.stringify(redactObject(parsed));
    return safe.length > maxLen ? `${safe.slice(0, maxLen - 3)}...` : safe;
  } catch {
    return trimmed.length > maxLen ? `${trimmed.slice(0, maxLen - 3)}...` : trimmed;
  }
}

export function sanitizeHeadersForTrace(headers: Headers): string {
  const safe: Record<string, string> = {};
  headers.forEach((value, key) => {
    safe[key] = SENSITIVE_KEYS.has(key.toLowerCase()) ? "***" : value.slice(0, 160);
  });
  return JSON.stringify(safe);
}

export function emitFrontendSpan(span: FrontendSpanPayload): void {
  if (typeof window === "undefined" || typeof fetch !== "function") {
    return;
  }
  const otlpAttrs = Object.entries(span.attributes).map(([key, val]) => {
    if (typeof val === "number") {
      return Number.isInteger(val)
        ? { key, value: { intValue: String(val) } }
        : { key, value: { doubleValue: val } };
    }
    if (typeof val === "boolean") {
      return { key, value: { boolValue: val } };
    }
    return { key, value: { stringValue: String(val) } };
  });

  const isError = span.statusCode >= 400 || span.statusCode === 0 || Boolean(span.errorMessage);
  const otlpBody = {
    resourceSpans: [
      {
        resource: {
          attributes: [
            { key: "service.name", value: { stringValue: "followupfinder-frontend" } },
            { key: "service.version", value: { stringValue: "1.0.0" } },
          ],
        },
        scopeSpans: [
          {
            scope: { name: "followupfinder.ui", version: "1.0.0" },
            spans: [
              {
                traceId: span.traceId,
                spanId: span.spanId,
                ...(span.parentSpanId ? { parentSpanId: span.parentSpanId } : {}),
                name: span.name,
                kind: 3, // SPAN_KIND_CLIENT
                startTimeUnixNano: span.startTimeUnixNano,
                endTimeUnixNano: span.endTimeUnixNano,
                attributes: otlpAttrs,
                status: isError
                  ? { code: 2, message: span.errorMessage || `HTTP ${span.statusCode}` }
                  : { code: 1 },
              },
            ],
          },
        ],
      },
    ],
  };

  // Fire-and-forget to Next.js same-origin proxy (/api/telemetry -> Tempo :4318)
  void fetch("/api/telemetry", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(otlpBody),
    keepalive: true,
  }).catch(() => {});
}
