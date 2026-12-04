import type {
  AIExtractDraftResponse,
  Activity,
  Contact,
  ContactInput,
  DashboardSummary,
  ExtractionLog,
  FollowUp,
  FollowUpApproveRequest,
  HealthStatus,
  NotificationSettings,
  NotificationTestResponse,
  PaginatedResponse,
  SearchResponse,
  TokenResponse,
  UpcomingFollowUps,
  User,
} from "@/types/api";
import {
  createTraceContext,
  emitFrontendSpan,
  getActiveFlowId,
  sanitizeBodyForTrace,
  sanitizeHeadersForTrace,
  startFlow,
  toUnixNanoString,
} from "./telemetry.ts";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8002"
).replace(/\/+$/, "");

/** Resolve the active backend origin cleanly for public domain, local ingress, or localhost dev. */
export function getApiBaseUrl(): string {
  if (typeof window !== "undefined") {
    const host = window.location?.hostname;
    if (host === "followupfinder.anandkumarjarvis.in") {
      return "https://followupfinder-api.anandkumarjarvis.in";
    }
    if (host === "followupfinder.online" || host === "www.followupfinder.online") {
      return "https://api.followupfinder.online";
    }
    if (host === "followupfinder.local") {
      return "http://api.followupfinder.local";
    }
    if (host === "localhost" || host === "127.0.0.1") {
      return API_BASE_URL.includes("localhost") || API_BASE_URL.includes("127.0.0.1")
        ? API_BASE_URL
        : "http://localhost:8002";
    }
  }
  return API_BASE_URL;
}

const TOKEN_STORAGE_KEY = "followupfinder_token";

export class ApiError extends Error {
  status: number;
  correlationId?: string;

  constructor(message: string, status: number, correlationId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.correlationId = correlationId;
  }
}

export function generateCorrelationId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `ff-${crypto.randomUUID().replace(/-/g, "").slice(0, 16)}`;
  }
  return `ff-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

function formatErrorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const loc = Array.isArray((item as { loc?: unknown }).loc)
            ? ((item as { loc: unknown[] }).loc.slice(1).join(".") || "field")
            : "field";
          const msg = (item as { msg?: string }).msg || "invalid value";
          return `${loc}: ${msg}`;
        }
        return String(item);
      })
      .join("; ");
  }
  return fallback;
}

interface TraceMeta {
  flowStep?: string;
  uiAction?: string;
  startFlowPrefix?: string;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  authRequired = true,
  traceMeta: TraceMeta = {}
): Promise<T> {
  const correlationId = generateCorrelationId();
  const traceCtx = createTraceContext();
  const flowId = traceMeta.startFlowPrefix
    ? startFlow(traceMeta.startFlowPrefix)
    : getActiveFlowId();
  const headers = new Headers(options.headers);
  headers.set("X-Correlation-ID", correlationId);
  headers.set("traceparent", traceCtx.traceparent);
  if (flowId) {
    headers.set("X-Flow-ID", flowId);
  }
  if (traceMeta.flowStep) {
    headers.set("X-Flow-Step", traceMeta.flowStep);
  }
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (authRequired) {
    const token = getStoredToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  const apiBaseUrl = getApiBaseUrl();
  const method = (options.method || "GET").toUpperCase();
  const targetUrl = `${apiBaseUrl}${path}`;
  const isHealthCheck = path === "/health" || path === "/api/health";
  const startMs = Date.now();
  const reqPayload = typeof options.body === "string" ? sanitizeBodyForTrace(options.body) : "";
  const reqHeadersJson = isHealthCheck ? "" : sanitizeHeadersForTrace(headers);

  let response: Response;
  try {
    response = await fetch(targetUrl, {
      ...options,
      headers,
    });
  } catch {
    if (!isHealthCheck) {
      const endMs = Date.now();
      emitFrontendSpan({
        name: traceMeta.uiAction || `UI ${method} ${path}`,
        traceId: traceCtx.traceId,
        spanId: traceCtx.spanId,
        startTimeUnixNano: toUnixNanoString(startMs),
        endTimeUnixNano: toUnixNanoString(endMs),
        statusCode: 0,
        errorMessage: `Network error reaching ${targetUrl}`,
        attributes: {
          "correlation.id": correlationId,
          ...(flowId ? { "flow.id": flowId } : {}),
          ...(traceMeta.flowStep ? { "flow.step": traceMeta.flowStep } : {}),
          "http.method": method,
          "http.url": targetUrl,
          "http.request.headers": reqHeadersJson,
          ...(reqPayload ? { "http.request.payload": reqPayload } : {}),
          duration_ms: endMs - startMs,
        },
      });
    }
    throw new ApiError(
      `Cannot reach backend API at ${apiBaseUrl}. Make sure FastAPI is running. (Trace ID: ${correlationId})`,
      0,
      correlationId
    );
  }

  const responseCid = response.headers.get("X-Correlation-ID") || correlationId;
  const text = await response.text();
  const endMs = Date.now();
  if (!isHealthCheck) {
    emitFrontendSpan({
      name: traceMeta.uiAction || `UI ${method} ${path}`,
      traceId: traceCtx.traceId,
      spanId: traceCtx.spanId,
      startTimeUnixNano: toUnixNanoString(startMs),
      endTimeUnixNano: toUnixNanoString(endMs),
      statusCode: response.status,
      errorMessage: response.ok ? undefined : sanitizeBodyForTrace(text, 300),
      attributes: {
        "correlation.id": responseCid,
        ...(flowId ? { "flow.id": flowId } : {}),
        ...(traceMeta.flowStep ? { "flow.step": traceMeta.flowStep } : {}),
        "http.method": method,
        "http.url": targetUrl,
        "http.status_code": response.status,
        "http.request.headers": reqHeadersJson,
        ...(reqPayload ? { "http.request.payload": reqPayload } : {}),
        ...(text ? { "http.response.payload": sanitizeBodyForTrace(text) } : {}),
        duration_ms: endMs - startMs,
      },
    });
  }

  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && authRequired) {
      setStoredToken(null);
    }
    throw new ApiError(
      formatErrorMessage(parsed, `Request failed with status ${response.status}`),
      response.status,
      responseCid
    );
  }

  return parsed as T;
}

export const api = {
  health: () => request<HealthStatus>("/health", {}, false),

  getAuthProviders: () =>
    request<{ google_enabled: boolean; public_signup_enabled: boolean }>(
      "/api/auth/providers",
      {},
      false,
      { flowStep: "0_auth_providers", uiAction: "UI: Load Auth Providers" }
    ),

  register: (payload: { name: string; email: string; password: string }) =>
    request<User>(
      "/api/auth/register",
      { method: "POST", body: JSON.stringify(payload) },
      false,
      { startFlowPrefix: "auth", flowStep: "1_register", uiAction: "UI: Register Account" }
    ),

  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>(
      "/api/auth/login",
      { method: "POST", body: JSON.stringify(payload) },
      false,
      { startFlowPrefix: "auth", flowStep: "1_login", uiAction: "UI: Login" }
    ),

  getMe: () =>
    request<User>("/api/auth/me", {}, true, {
      flowStep: "1_session_me",
      uiAction: "UI: Verify Session",
    }),

  extractNoteDraft: (text: string) =>
    request<AIExtractDraftResponse>(
      "/api/followups/extract",
      {
        method: "POST",
        body: JSON.stringify({ text }),
      },
      true,
      { startFlowPrefix: "flow", flowStep: "2_ai_extract", uiAction: "UI: Extract Note with AI" }
    ),

  approveFollowUp: (payload: FollowUpApproveRequest) =>
    request<FollowUp>(
      "/api/followups/approve",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      true,
      { flowStep: "4_approve_save", uiAction: "UI: Approve AI Draft & Save to MongoDB" }
    ),

  createFollowUp: (payload: FollowUpApproveRequest) =>
    request<FollowUp>(
      "/api/followups",
      {
        method: "POST",
        body: JSON.stringify({
          contact_id: payload.contact_id,
          contact: payload.contact,
          event: payload.event,
          followup: payload.followup,
          source: {
            original_text: payload.original_text || null,
            created_by: "manual",
            reviewed_by_user: true,
          },
        }),
      },
      true,
      { startFlowPrefix: "manual", flowStep: "3_manual_submit", uiAction: "UI: Manual Follow-Up Submit" }
    ),

  listFollowUps: (params: { status?: string; q?: string; page?: number; limit?: number } = {}) => {
    const sp = new URLSearchParams();
    if (params.status) sp.set("status", params.status);
    if (params.q) sp.set("q", params.q);
    if (params.page) sp.set("page", String(params.page));
    if (params.limit) sp.set("limit", String(params.limit));
    const qs = sp.toString();
    return request<PaginatedResponse<FollowUp>>(`/api/followups${qs ? `?${qs}` : ""}`);
  },

  updateFollowUp: (id: string, payload: Partial<FollowUpApproveRequest>) =>
    request<FollowUp>(`/api/followups/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  completeFollowUp: (id: string) =>
    request<FollowUp>(`/api/followups/${id}/complete`, { method: "PATCH" }),

  cancelFollowUp: (id: string) =>
    request<FollowUp>(`/api/followups/${id}/cancel`, { method: "PATCH" }),

  listContacts: (params: { q?: string; page?: number; limit?: number } = {}) => {
    const sp = new URLSearchParams();
    if (params.q) sp.set("q", params.q);
    if (params.page) sp.set("page", String(params.page));
    if (params.limit) sp.set("limit", String(params.limit));
    const qs = sp.toString();
    return request<PaginatedResponse<Contact>>(`/api/contacts${qs ? `?${qs}` : ""}`);
  },

  createContact: (payload: ContactInput) =>
    request<Contact>("/api/contacts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateContact: (id: string, payload: Partial<ContactInput>) =>
    request<Contact>(`/api/contacts/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getDashboardSummary: () => request<DashboardSummary>("/api/dashboard/summary"),
  getUpcomingFollowUps: () => request<UpcomingFollowUps>("/api/dashboard/upcoming"),

  listActivities: (page = 1, limit = 30) =>
    request<PaginatedResponse<Activity>>(`/api/activities?page=${page}&limit=${limit}`),

  listExtractionLogs: (page = 1, limit = 20) =>
    request<PaginatedResponse<ExtractionLog>>(
      `/api/followups/extraction-logs?page=${page}&limit=${limit}`
    ),

  search: (q: string) =>
    request<SearchResponse>(`/api/search?q=${encodeURIComponent(q)}`),

  getNotificationSettings: () =>
    request<NotificationSettings>("/api/notifications/settings"),

  updateNotificationSettings: (
    payload: Omit<NotificationSettings, "smtp_configured">
  ) =>
    request<NotificationSettings>("/api/notifications/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  sendTestNotification: () =>
    request<NotificationTestResponse>("/api/notifications/test", {
      method: "POST",
    }),
};
