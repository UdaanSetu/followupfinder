"use client";

import {
  Building2,
  Calendar,
  Check,
  MessageCircle,
  Pencil,
  Phone,
  Sparkles,
  XCircle,
} from "lucide-react";
import type { FollowUp } from "@/types/api";

interface FollowUpCardProps {
  item: FollowUp;
  busyId: string | null;
  onComplete: (id: string) => void;
  onCancel: (id: string) => void;
  onEdit: (item: FollowUp) => void;
}

const FOLLOWUP_BADGE: Record<string, string> = {
  pending: "bg-amber-50 text-amber-800 border-amber-200",
  completed: "bg-emerald-50 text-emerald-800 border-emerald-200",
  cancelled: "bg-slate-100 text-slate-600 border-slate-200",
  not_required: "bg-slate-50 text-slate-500 border-slate-200",
};

const EVENT_BADGE: Record<string, string> = {
  completed: "bg-sky-50 text-sky-700 border-sky-200",
  planned: "bg-indigo-50 text-indigo-700 border-indigo-200",
  pending: "bg-orange-50 text-orange-700 border-orange-200",
  cancelled: "bg-rose-50 text-rose-700 border-rose-200",
  unknown: "bg-slate-50 text-slate-600 border-slate-200",
};

function formatDate(iso: string | null): string {
  if (!iso) return "Not scheduled";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function FollowUpCard({
  item,
  busyId,
  onComplete,
  onCancel,
  onEdit,
}: FollowUpCardProps) {
  const isBusy = busyId === item.id;
  const isPending = item.followup.status === "pending";
  const isOverdue =
    isPending &&
    item.followup.scheduled_at &&
    new Date(item.followup.scheduled_at).getTime() < Date.now();

  const whatsappDigits = (item.contact?.phone || "").replace(/[^\d]/g, "");
  const whatsappMsg = encodeURIComponent(
    `Hi ${item.contact?.name || ""}, following up regarding ${
      item.event.description || item.event.type || "our discussion"
    }.`
  );
  const whatsappUrl = whatsappDigits
    ? `https://wa.me/${whatsappDigits}?text=${whatsappMsg}`
    : `https://wa.me/?text=${whatsappMsg}`;

  return (
    <div
      className={`bg-white rounded-xl border p-4 shadow-2xs transition hover:shadow-sm ${
        isOverdue ? "border-rose-300 bg-rose-50/20" : "border-slate-200"
      }`}
    >
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-slate-900">
              {item.contact?.name || "Unknown Contact"}
            </span>
            {item.contact?.organization && (
              <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                <Building2 className="h-3.5 w-3.5" />
                {item.contact.organization}
              </span>
            )}
            {item.source.created_by === "ai" && (
              <span className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                <Sparkles className="h-3 w-3" />
                AI Verified
              </span>
            )}
          </div>

          <p className="text-sm text-slate-700">
            <span className="font-medium capitalize">{item.event.type || "event"}</span>
            {item.event.description ? ` — ${item.event.description}` : ""}
            {item.event.amount !== null && item.event.amount !== undefined && (
              <span className="ml-2 font-semibold text-slate-900">
                ({item.event.currency || "INR"} {item.event.amount.toLocaleString()})
              </span>
            )}
          </p>

          <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
            <span
              className={`px-2 py-0.5 rounded-full border font-medium ${
                FOLLOWUP_BADGE[item.followup.status] || FOLLOWUP_BADGE.pending
              }`}
            >
              Follow-up: {item.followup.status}
            </span>

            {item.event.status && (
              <span
                className={`px-2 py-0.5 rounded-full border font-medium ${
                  EVENT_BADGE[item.event.status] || EVENT_BADGE.unknown
                }`}
              >
                Event: {item.event.status}
              </span>
            )}

            {item.followup.required && (
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border ${
                  isOverdue
                    ? "bg-rose-50 text-rose-700 border-rose-200 font-medium"
                    : "bg-slate-50 text-slate-600 border-slate-200"
                }`}
              >
                <Calendar className="h-3.5 w-3.5" />
                <span className="capitalize">{item.followup.action || "action"}</span> ·{" "}
                {formatDate(item.followup.scheduled_at)}
              </span>
            )}

            {item.contact?.phone && (
              <span className="inline-flex items-center gap-1 text-slate-500">
                <Phone className="h-3 w-3" />
                {item.contact.phone}
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {isPending && (
            <>
              <button
                type="button"
                disabled={isBusy}
                onClick={() => onComplete(item.id)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-medium cursor-pointer"
              >
                <Check className="h-3.5 w-3.5" />
                Complete
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={() => onCancel(item.id)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 disabled:opacity-50 text-slate-700 text-xs font-medium cursor-pointer"
              >
                <XCircle className="h-3.5 w-3.5" />
                Cancel
              </button>
            </>
          )}
          <a
            href={whatsappUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-50 border border-emerald-200 hover:bg-emerald-100 text-emerald-700 text-xs font-medium"
          >
            <MessageCircle className="h-3.5 w-3.5" />
            WhatsApp
          </a>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => onEdit(item)}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 disabled:opacity-50 text-slate-700 text-xs font-medium cursor-pointer"
          >
            <Pencil className="h-3.5 w-3.5" />
            Edit
          </button>
        </div>
      </div>
    </div>
  );
}
