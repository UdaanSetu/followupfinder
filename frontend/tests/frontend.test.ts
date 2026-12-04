import test from "node:test";
import assert from "node:assert/strict";
import {
  EVENT_STATUSES,
  EVENT_TYPES,
  FOLLOWUP_ACTIONS,
  FOLLOWUP_STATUSES,
} from "../src/types/api.ts";

test("frontend API domain constants keep event.status and followup.status distinct", () => {
  assert.ok(EVENT_TYPES.includes("quotation"));
  assert.ok(EVENT_STATUSES.includes("completed"));
  assert.ok(FOLLOWUP_ACTIONS.includes("call"));
  assert.ok(FOLLOWUP_STATUSES.includes("pending"));
  assert.ok(FOLLOWUP_STATUSES.includes("not_required"));
});

test("frontend api client sends Bearer token and handles FastAPI validation arrays", async () => {
  const storage = new Map<string, string>();
  (globalThis as Record<string, unknown>).window = {
    localStorage: {
      getItem: (k: string) => storage.get(k) ?? null,
      setItem: (k: string, v: string) => storage.set(k, v),
      removeItem: (k: string) => storage.delete(k),
    },
  };

  let capturedAuthHeader: string | null = null;
  let capturedCorrelationId: string | null = null;
  let capturedTraceParent: string | null = null;
  let capturedFlowStep: string | null = null;
  let capturedOtlpSpanName: string | null = null;
  globalThis.fetch = (async (_url: string | URL | Request, init?: RequestInit) => {
    if (String(_url).endsWith("/api/telemetry")) {
      const parsedTelemetry = init?.body ? JSON.parse(String(init.body)) : {};
      capturedOtlpSpanName = parsedTelemetry?.resourceSpans?.[0]?.scopeSpans?.[0]?.spans?.[0]?.name ?? null;
      return new Response(JSON.stringify({ accepted: true }), { status: 200 });
    }
    const headers = new Headers(init?.headers);
    capturedAuthHeader = headers.get("Authorization");
    capturedCorrelationId = headers.get("X-Correlation-ID");
    capturedTraceParent = headers.get("traceparent");
    capturedFlowStep = headers.get("X-Flow-Step");
    return new Response(
      JSON.stringify({
        extraction_log_id: "log1",
        input_text: "Call Rahul tomorrow",
        ai_output: {},
        draft: {
          contact: { name: "Rahul", organization: null },
          matched_contact_id: null,
          matched_contact: null,
          event: { type: "call", description: null, amount: null, currency: null, status: "planned" },
          followup: {
            required: true,
            action: "call",
            scheduled_at: "2026-12-03T10:00:00Z",
            date_expression: "tomorrow",
            status: "pending",
          },
          needs_review_fields: [],
        },
        model: { name: "Qwen3-0.6B", adapter: "LoRA Round3" },
      }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    );
  }) as typeof fetch;

  const { api, getApiBaseUrl, setStoredToken } = await import("../src/lib/api.ts");
  assert.equal(getApiBaseUrl(), "http://localhost:8002");
  (globalThis as Record<string, unknown>).window = {
    ...(globalThis.window as unknown as Record<string, unknown>),
    location: { hostname: "followupfinder.online" },
  };
  assert.equal(getApiBaseUrl(), "https://api.followupfinder.online");
  (globalThis as Record<string, unknown>).window = {
    ...(globalThis.window as unknown as Record<string, unknown>),
    location: { hostname: "followupfinder.anandkumarjarvis.in" },
  };
  assert.equal(getApiBaseUrl(), "https://followupfinder-api.anandkumarjarvis.in");
  (globalThis as Record<string, unknown>).window = {
    ...(globalThis.window as unknown as Record<string, unknown>),
    location: { hostname: "localhost" },
  };
  setStoredToken("jwt-demo-token");
  const draft = await api.extractNoteDraft("Call Rahul tomorrow");
  assert.equal(capturedAuthHeader, "Bearer jwt-demo-token");
  assert.ok(capturedCorrelationId && capturedCorrelationId.startsWith("ff-"));
  assert.ok(capturedTraceParent && capturedTraceParent.startsWith("00-"));
  assert.equal(capturedFlowStep, "2_ai_extract");
  assert.equal(capturedOtlpSpanName, "UI: Extract Note with AI");
  assert.equal(draft.draft.contact.name, "Rahul");

  // Simulate 422 array error formatting
  globalThis.fetch = (async () =>
    new Response(
      JSON.stringify({
        detail: [{ loc: ["body", "contact", "email"], msg: "Invalid email address format" }],
      }),
      { status: 422 }
    )) as typeof fetch;

  await assert.rejects(() => api.getMe(), /contact\.email: Invalid email address format/);
});
