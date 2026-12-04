import { Platform } from "react-native";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { buildTraceHeaders, type FlowStep } from "./telemetry";
import type {
  AIExtractDraftResponse,
  AuthProviders,
  Contact,
  ContactInput,
  DashboardSummary,
  FollowUp,
  FollowUpApproveRequest,
  HealthStatus,
  PaginatedResponse,
  SearchResponse,
  TokenResponse,
  UpcomingFollowUps,
  User,
} from "../types/api";

const TOKEN_KEY = "followupfinder_mobile_token";
const API_URL_KEY = "followupfinder_mobile_api_url";

export const DEFAULT_API_URL = (
  process.env.EXPO_PUBLIC_API_URL || "https://followupfinder-api.anandkumarjarvis.in"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function getApiBaseUrl(): Promise<string> {
  const stored = await AsyncStorage.getItem(API_URL_KEY);
  if (stored) return stored.replace(/\/+$/, "");
  if (Platform.OS === "web" && typeof window !== "undefined") {
    return `${window.location.protocol}//${window.location.hostname}:8002`;
  }
  return DEFAULT_API_URL;
}

export async function setApiBaseUrl(url: string): Promise<string> {
  const cleaned = url.trim().replace(/\/+$/, "");
  await AsyncStorage.setItem(API_URL_KEY, cleaned);
  return cleaned;
}

export async function getStoredToken(): Promise<string | null> {
  return AsyncStorage.getItem(TOKEN_KEY);
}

export async function setStoredToken(token: string | null): Promise<void> {
  if (token) {
    await AsyncStorage.setItem(TOKEN_KEY, token);
  } else {
    await AsyncStorage.removeItem(TOKEN_KEY);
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

async function request<T>(
  path: string,
  options: RequestInit = {},
  authRequired = true,
  flowStep: FlowStep = "dashboard"
): Promise<T> {
  const baseUrl = await getApiBaseUrl();
  const headers: Record<string, string> = {
    ...buildTraceHeaders(flowStep),
    ...(options.headers as Record<string, string> | undefined),
  };
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (authRequired) {
    const token = await getStoredToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }

  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...options,
      headers,
    });
  } catch (err) {
    const reason = err instanceof Error && err.message ? ` (${err.message})` : "";
    throw new ApiError(
      `Cannot connect to backend at ${baseUrl}${reason}. Check Server URL in Settings.`,
      0
    );
  }

  const text = await response.text();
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
      await setStoredToken(null);
    }
    throw new ApiError(
      formatErrorMessage(parsed, `Request failed with status ${response.status}`),
      response.status
    );
  }

  return parsed as T;
}

export const mobileApi = {
  health: () => request<HealthStatus>("/health", {}, false, "health"),

  getAuthProviders: () =>
    request<AuthProviders>("/api/auth/providers", {}, false, "1_login"),

  register: (payload: { name: string; email: string; password: string }) =>
    request<User>(
      "/api/auth/register",
      { method: "POST", body: JSON.stringify(payload) },
      false,
      "1_register"
    ),

  login: (payload: { email: string; password: string }) =>
    request<TokenResponse>(
      "/api/auth/login",
      { method: "POST", body: JSON.stringify(payload) },
      false,
      "1_login"
    ),

  getMe: () => request<User>("/api/auth/me", {}, true, "1_login"),

  extractNoteDraft: (text: string) =>
    request<AIExtractDraftResponse>(
      "/api/followups/extract",
      {
        method: "POST",
        body: JSON.stringify({ text }),
      },
      true,
      "2_ai_extract"
    ),

  approveFollowUp: (payload: FollowUpApproveRequest) =>
    request<FollowUp>(
      "/api/followups/approve",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      true,
      "4_approve_save"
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
      "3_manual_submit"
    ),

  listFollowUps: (params: { status?: string; limit?: number } = {}) => {
    const sp = new URLSearchParams();
    if (params.status) sp.set("status", params.status);
    if (params.limit) sp.set("limit", String(params.limit));
    const qs = sp.toString();
    return request<PaginatedResponse<FollowUp>>(
      `/api/followups${qs ? `?${qs}` : ""}`,
      {},
      true,
      "dashboard"
    );
  },

  completeFollowUp: (id: string) =>
    request<FollowUp>(
      `/api/followups/${id}/complete`,
      { method: "PATCH" },
      true,
      "followup_action"
    ),

  cancelFollowUp: (id: string) =>
    request<FollowUp>(
      `/api/followups/${id}/cancel`,
      { method: "PATCH" },
      true,
      "followup_action"
    ),

  listContacts: (limit = 100) =>
    request<PaginatedResponse<Contact>>(`/api/contacts?limit=${limit}`, {}, true, "dashboard"),

  createContact: (payload: ContactInput) =>
    request<Contact>(
      "/api/contacts",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      true,
      "contact_action"
    ),

  getDashboardSummary: () =>
    request<DashboardSummary>("/api/dashboard/summary", {}, true, "dashboard"),
  getUpcomingFollowUps: () =>
    request<UpcomingFollowUps>("/api/dashboard/upcoming", {}, true, "dashboard"),

  search: (q: string) =>
    request<SearchResponse>(`/api/search?q=${encodeURIComponent(q)}`, {}, true, "dashboard"),
};
