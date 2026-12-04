"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, Sparkles, X } from "lucide-react";
import { api } from "@/lib/api";
import {
  EVENT_STATUSES,
  EVENT_TYPES,
  FOLLOWUP_ACTIONS,
  FOLLOWUP_STATUSES,
  type AIExtractDraftResponse,
  type Contact,
  type EventStatus,
  type EventType,
  type FollowUp,
  type FollowUpAction,
  type FollowUpApproveRequest,
  type FollowUpStatus,
} from "@/types/api";

interface FollowUpReviewModalProps {
  isOpen: boolean;
  mode: "ai_draft" | "manual" | "edit";
  aiDraft: AIExtractDraftResponse | null;
  editingFollowUp: FollowUp | null;
  contacts: Contact[];
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

function toDatetimeLocalValue(isoString: string | null | undefined): string {
  if (!isoString) return "";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

function fromDatetimeLocalToIso(localValue: string): string | null {
  if (!localValue.trim()) return null;
  const parsed = new Date(localValue);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toISOString();
}

export function FollowUpReviewModal({
  isOpen,
  mode,
  aiDraft,
  editingFollowUp,
  contacts,
  onClose,
  onSaved,
}: FollowUpReviewModalProps) {
  const [selectedContactId, setSelectedContactId] = useState<string>("");
  const [contactName, setContactName] = useState("");
  const [contactOrg, setContactOrg] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [contactNotes, setContactNotes] = useState("");

  const [eventType, setEventType] = useState<string>("quotation");
  const [eventDescription, setEventDescription] = useState("");
  const [eventAmount, setEventAmount] = useState("");
  const [eventCurrency, setEventCurrency] = useState("INR");
  const [eventStatus, setEventStatus] = useState<string>("completed");

  const [followupRequired, setFollowupRequired] = useState(true);
  const [followupAction, setFollowupAction] = useState<string>("call");
  const [scheduledAt, setScheduledAt] = useState("");
  const [dateExpression, setDateExpression] = useState("");
  const [followupStatus, setFollowupStatus] = useState<FollowUpStatus>("pending");
  const [originalText, setOriginalText] = useState("");

  const [showRawJson, setShowRawJson] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setError(null);
    setShowRawJson(false);

    if (mode === "ai_draft" && aiDraft) {
      const { draft } = aiDraft;
      const matched = draft.matched_contact;
      setSelectedContactId(draft.matched_contact_id || "");
      setContactName(matched?.name || draft.contact.name || "");
      setContactOrg(matched?.organization || draft.contact.organization || "");
      setContactPhone(matched?.phone || "");
      setContactEmail(matched?.email || "");
      setContactNotes("");

      setEventType(draft.event.type || "other");
      setEventDescription(draft.event.description || "");
      setEventAmount(
        draft.event.amount !== null && draft.event.amount !== undefined
          ? String(draft.event.amount)
          : ""
      );
      setEventCurrency(draft.event.currency || "INR");
      setEventStatus(draft.event.status || "completed");

      setFollowupRequired(draft.followup.required);
      setFollowupAction(draft.followup.action || "call");
      setScheduledAt(toDatetimeLocalValue(draft.followup.scheduled_at));
      setDateExpression(draft.followup.date_expression || "");
      setFollowupStatus(draft.followup.status || "pending");
      setOriginalText(aiDraft.input_text);
    } else if (mode === "edit" && editingFollowUp) {
      setSelectedContactId(editingFollowUp.contact_id || "");
      setContactName(editingFollowUp.contact?.name || "");
      setContactOrg(editingFollowUp.contact?.organization || "");
      setContactPhone(editingFollowUp.contact?.phone || "");
      setContactEmail(editingFollowUp.contact?.email || "");
      setContactNotes("");

      setEventType(editingFollowUp.event.type || "other");
      setEventDescription(editingFollowUp.event.description || "");
      setEventAmount(
        editingFollowUp.event.amount !== null && editingFollowUp.event.amount !== undefined
          ? String(editingFollowUp.event.amount)
          : ""
      );
      setEventCurrency(editingFollowUp.event.currency || "INR");
      setEventStatus(editingFollowUp.event.status || "completed");

      setFollowupRequired(editingFollowUp.followup.required);
      setFollowupAction(editingFollowUp.followup.action || "call");
      setScheduledAt(toDatetimeLocalValue(editingFollowUp.followup.scheduled_at));
      setDateExpression(editingFollowUp.followup.date_expression || "");
      setFollowupStatus(editingFollowUp.followup.status || "pending");
      setOriginalText(editingFollowUp.source.original_text || "");
    } else {
      setSelectedContactId("");
      setContactName("");
      setContactOrg("");
      setContactPhone("");
      setContactEmail("");
      setContactNotes("");
      setEventType("quotation");
      setEventDescription("");
      setEventAmount("");
      setEventCurrency("INR");
      setEventStatus("completed");
      setFollowupRequired(true);
      setFollowupAction("call");
      setScheduledAt("");
      setDateExpression("");
      setFollowupStatus("pending");
      setOriginalText("");
    }
  }, [isOpen, mode, aiDraft, editingFollowUp]);

  if (!isOpen) return null;

  const needsReview = new Set(aiDraft?.draft.needs_review_fields || []);

  function handleSelectExistingContact(id: string) {
    setSelectedContactId(id);
    if (!id) return;
    const found = contacts.find((c) => c.id === id);
    if (found) {
      setContactName(found.name);
      setContactOrg(found.organization || "");
      setContactPhone(found.phone || "");
      setContactEmail(found.email || "");
      setContactNotes(found.notes || "");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);

    if (!selectedContactId && !contactName.trim()) {
      setError("Please select an existing contact or enter a contact name.");
      return;
    }

    const parsedAmount = eventAmount.trim() ? Number(eventAmount.trim()) : null;
    if (parsedAmount !== null && (Number.isNaN(parsedAmount) || parsedAmount < 0)) {
      setError("Amount must be a valid non-negative number.");
      return;
    }

    const payload: FollowUpApproveRequest = {
      extraction_log_id: mode === "ai_draft" ? aiDraft?.extraction_log_id || null : null,
      contact_id: selectedContactId || null,
      contact: contactName.trim()
        ? {
            name: contactName.trim(),
            organization: contactOrg.trim() || null,
            phone: contactPhone.trim() || null,
            email: contactEmail.trim() || null,
            notes: contactNotes.trim() || null,
          }
        : null,
      event: {
        type: (eventType || null) as EventType | null,
        description: eventDescription.trim() || null,
        amount: parsedAmount,
        currency: eventCurrency.trim() || null,
        status: (eventStatus || null) as EventStatus | null,
      },
      followup: {
        required: followupRequired,
        action: followupRequired ? ((followupAction || "call") as FollowUpAction) : null,
        scheduled_at: followupRequired ? fromDatetimeLocalToIso(scheduledAt) : null,
        date_expression: followupRequired ? dateExpression.trim() || null : null,
        status: followupRequired
          ? followupStatus === "not_required"
            ? "pending"
            : followupStatus
          : "not_required",
      },
      original_text: originalText.trim() || null,
    };

    setSubmitting(true);
    try {
      if (mode === "ai_draft") {
        await api.approveFollowUp(payload);
      } else if (mode === "edit" && editingFollowUp) {
        await api.updateFollowUp(editingFollowUp.id, {
          contact_id: selectedContactId || editingFollowUp.contact_id,
          event: payload.event,
          followup: payload.followup,
        });
      } else {
        await api.createFollowUp(payload);
      }
      await onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save follow-up.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-xs p-4 overflow-y-auto">
      <div className="w-full max-w-2xl bg-white rounded-2xl shadow-2xl border border-slate-200 my-8 overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 bg-slate-50 border-b border-slate-200">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {mode === "ai_draft"
                  ? "Review AI Extraction Before Saving"
                  : mode === "edit"
                    ? "Edit Follow-Up"
                    : "Create Follow-Up Manually"}
              </h2>
              {mode === "ai_draft" && aiDraft && (
                <p className="text-xs text-slate-500">
                  Auto-filled by {aiDraft.model.name} ({aiDraft.model.adapter}). Edit any field
                  and click Submit to save to MongoDB.
                </p>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70"
            aria-label="Close modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-5 max-h-[80vh] overflow-y-auto">
          {mode === "ai_draft" && aiDraft && (
            <div className="rounded-xl bg-indigo-50/70 border border-indigo-200 px-4 py-3 text-sm text-indigo-950">
              <span className="font-semibold text-indigo-700 text-xs uppercase tracking-wide block mb-1">
                Original Note
              </span>
              &ldquo;{aiDraft.input_text}&rdquo;
            </div>
          )}

          {mode === "ai_draft" && needsReview.size > 0 && (
            <div className="rounded-xl bg-amber-50 border border-amber-200 px-4 py-2.5 flex items-start gap-2.5 text-xs text-amber-900">
              <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold">Needs quick check:</span> AI could not confidently
                fill {Array.from(needsReview).join(", ")}. Please verify before submitting.
              </div>
            </div>
          )}

          {error && (
            <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}

          {/* Contact Section */}
          <div className="rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                1. Contact Person / Organization
              </h3>
              {aiDraft?.draft.matched_contact && (
                <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Matched existing contact
                </span>
              )}
            </div>

            {contacts.length > 0 && (
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Link Existing Contact (or leave as &ldquo;Create / Match by Name&rdquo;)
                </label>
                <select
                  value={selectedContactId}
                  onChange={(e) => handleSelectExistingContact(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="">+ Create new or auto-match by name</option>
                  {contacts.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                      {c.organization ? ` (${c.organization})` : ""}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Contact Name <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  required={!selectedContactId}
                  value={contactName}
                  onChange={(e) => setContactName(e.target.value)}
                  placeholder="e.g., Rahul Sharma"
                  className={`w-full px-3 py-2 border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 ${
                    needsReview.has("contact.name") && !contactName
                      ? "border-amber-400 bg-amber-50/40"
                      : "border-slate-300"
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Organization
                </label>
                <input
                  type="text"
                  value={contactOrg}
                  onChange={(e) => setContactOrg(e.target.value)}
                  placeholder="e.g., ABC Technologies"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Phone</label>
                <input
                  type="text"
                  value={contactPhone}
                  onChange={(e) => setContactPhone(e.target.value)}
                  placeholder="+91 9876543210"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Email</label>
                <input
                  type="email"
                  value={contactEmail}
                  onChange={(e) => setContactEmail(e.target.value)}
                  placeholder="rahul@example.com"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
          </div>

          {/* Business Event Section */}
          <div className="rounded-xl border border-slate-200 p-4 space-y-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              2. Business Event (What Happened)
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Event Type
                </label>
                <select
                  value={eventType}
                  onChange={(e) => setEventType(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  {EVENT_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Event Status
                </label>
                <select
                  value={eventStatus}
                  onChange={(e) => setEventStatus(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  {EVENT_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Description
                </label>
                <input
                  type="text"
                  value={eventDescription}
                  onChange={(e) => setEventDescription(e.target.value)}
                  placeholder="e.g., Website development quotation"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Amount</label>
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={eventAmount}
                  onChange={(e) => setEventAmount(e.target.value)}
                  placeholder="50000"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Currency</label>
                <input
                  type="text"
                  value={eventCurrency}
                  onChange={(e) => setEventCurrency(e.target.value)}
                  placeholder="INR"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </div>
          </div>

          {/* Next Follow-Up Action Section */}
          <div className="rounded-xl border border-slate-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                3. Next Follow-Up Action
              </h3>
              <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
                <input
                  type="checkbox"
                  checked={followupRequired}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setFollowupRequired(checked);
                    setFollowupStatus(checked ? "pending" : "not_required");
                  }}
                  className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                Follow-up required
              </label>
            </div>

            {followupRequired && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Action</label>
                  <select
                    value={followupAction}
                    onChange={(e) => setFollowupAction(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  >
                    {FOLLOWUP_ACTIONS.map((a) => (
                      <option key={a} value={a}>
                        {a}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">
                    Scheduled Date &amp; Time
                  </label>
                  <input
                    type="datetime-local"
                    value={scheduledAt}
                    onChange={(e) => setScheduledAt(e.target.value)}
                    className={`w-full px-3 py-2 border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 ${
                      needsReview.has("followup.scheduled_at") && !scheduledAt
                        ? "border-amber-400 bg-amber-50/40"
                        : "border-slate-300"
                    }`}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">
                    Date Expression
                  </label>
                  <input
                    type="text"
                    value={dateExpression}
                    onChange={(e) => setDateExpression(e.target.value)}
                    placeholder="e.g., tomorrow"
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">
                    Follow-up Status
                  </label>
                  <select
                    value={followupStatus}
                    onChange={(e) => setFollowupStatus(e.target.value as FollowUpStatus)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  >
                    {FOLLOWUP_STATUSES.filter((s) => s !== "not_required").map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            )}
          </div>

          {/* Raw AI JSON Toggle */}
          {mode === "ai_draft" && aiDraft && (
            <div className="rounded-xl border border-slate-200 overflow-hidden">
              <button
                type="button"
                onClick={() => setShowRawJson((prev) => !prev)}
                className="w-full px-4 py-2.5 bg-slate-50 flex items-center justify-between text-xs font-medium text-slate-600 hover:bg-slate-100"
              >
                <span>Inspect Raw AI JSON Output (from AI Service)</span>
                {showRawJson ? (
                  <ChevronUp className="h-4 w-4" />
                ) : (
                  <ChevronDown className="h-4 w-4" />
                )}
              </button>
              {showRawJson && (
                <pre className="p-3 bg-slate-900 text-emerald-300 text-xs overflow-x-auto">
                  {JSON.stringify(aiDraft.ai_output, null, 2)}
                </pre>
              )}
            </div>
          )}

          {/* Footer Actions */}
          <div className="flex items-center justify-end gap-3 pt-2 border-t border-slate-200">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-lg border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-sm font-medium text-white shadow-sm cursor-pointer"
            >
              {submitting
                ? "Saving to MongoDB..."
                : mode === "ai_draft"
                  ? "Approve & Save Follow-up"
                  : mode === "edit"
                    ? "Save Changes"
                    : "Save Follow-up"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
