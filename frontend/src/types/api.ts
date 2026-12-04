export const EVENT_TYPES = [
  "quotation",
  "payment",
  "meeting",
  "call",
  "message",
  "email",
  "appointment",
  "order",
  "delivery",
  "document",
  "project",
  "service",
  "visit",
  "complaint",
  "proposal",
  "other",
] as const;

export const EVENT_STATUSES = [
  "planned",
  "completed",
  "pending",
  "cancelled",
  "unknown",
] as const;

export const FOLLOWUP_ACTIONS = [
  "call",
  "message",
  "email",
  "meeting",
  "other",
] as const;

export const FOLLOWUP_STATUSES = [
  "pending",
  "completed",
  "cancelled",
  "not_required",
] as const;

export type EventType = (typeof EVENT_TYPES)[number];
export type EventStatus = (typeof EVENT_STATUSES)[number];
export type FollowUpAction = (typeof FOLLOWUP_ACTIONS)[number];
export type FollowUpStatus = (typeof FOLLOWUP_STATUSES)[number];

export interface User {
  id: string;
  name: string;
  email: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Contact {
  id: string;
  user_id: string;
  name: string;
  organization: string | null;
  phone: string | null;
  email: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface ContactSummary {
  id: string;
  name: string | null;
  organization: string | null;
  phone: string | null;
  email: string | null;
}

export interface ContactInput {
  name: string;
  organization?: string | null;
  phone?: string | null;
  email?: string | null;
  notes?: string | null;
}

export interface EventData {
  type: EventType | null;
  description: string | null;
  amount: number | null;
  currency: string | null;
  status: EventStatus | null;
}

export interface FollowUpActionData {
  required: boolean;
  action: FollowUpAction | string | null;
  scheduled_at: string | null;
  date_expression: string | null;
  status: FollowUpStatus;
}

export interface SourceData {
  original_text: string | null;
  created_by: "ai" | "manual";
  reviewed_by_user: boolean;
}

export interface FollowUp {
  id: string;
  user_id: string;
  contact_id: string | null;
  contact: ContactSummary | null;
  event: EventData;
  followup: FollowUpActionData;
  source: SourceData;
  created_at: string;
  updated_at: string;
}

export interface FollowUpDraft {
  contact: {
    name: string | null;
    organization: string | null;
  };
  matched_contact_id: string | null;
  matched_contact: ContactSummary | null;
  event: EventData;
  followup: FollowUpActionData;
  needs_review_fields: string[];
}

export interface AIExtractDraftResponse {
  extraction_log_id: string;
  input_text: string;
  ai_output: Record<string, unknown>;
  draft: FollowUpDraft;
  model: {
    name: string;
    adapter: string;
  };
}

export interface FollowUpApproveRequest {
  extraction_log_id?: string | null;
  contact_id?: string | null;
  contact?: ContactInput | null;
  event: EventData;
  followup: {
    required: boolean;
    action: string | null;
    scheduled_at: string | null;
    date_expression: string | null;
    status: FollowUpStatus;
  };
  original_text?: string | null;
}

export interface DashboardSummary {
  total_followups: number;
  pending_count: number;
  completed_count: number;
  cancelled_count: number;
  overdue_count: number;
  due_today_count: number;
  total_contacts: number;
  total_pipeline_amount: number;
  pending_amount: number;
}

export interface UpcomingFollowUps {
  overdue: FollowUp[];
  today: FollowUp[];
  upcoming: FollowUp[];
}

export interface Activity {
  id: string;
  user_id: string;
  followup_id: string | null;
  contact_id: string | null;
  type: string;
  description: string;
  correlation_id?: string | null;
  created_at: string;
}

export interface ExtractionLog {
  id: string;
  user_id: string;
  input_text: string;
  ai_output: Record<string, unknown>;
  final_output: Record<string, unknown> | null;
  model: {
    name: string;
    adapter: string;
  };
  correlation_id?: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface SearchResponse {
  query: string;
  contacts: Contact[];
  followups: FollowUp[];
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  limit: number;
  pages: number;
}

export interface HealthStatus {
  status: string;
  database: string;
  ai_service: {
    status: string;
    model_loaded?: boolean;
    device?: string | null;
    detail?: string;
  };
}

export interface NotificationSettings {
  ntfy_enabled: boolean;
  ntfy_topic: string | null;
  email_enabled: boolean;
  email_address: string | null;
  browser_enabled: boolean;
  remind_before_minutes: number;
  smtp_configured: boolean;
}

export interface NotificationTestResponse {
  sent_channels: string[];
  errors: Record<string, string>;
}
