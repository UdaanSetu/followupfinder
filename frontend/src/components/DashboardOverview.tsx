"use client";

import { AlertCircle, CalendarCheck, Clock, IndianRupee, Users } from "lucide-react";
import { FollowUpCard } from "@/components/FollowUpCard";
import type { DashboardSummary, FollowUp, UpcomingFollowUps } from "@/types/api";

interface DashboardOverviewProps {
  summary: DashboardSummary | null;
  upcoming: UpcomingFollowUps | null;
  busyId: string | null;
  onComplete: (id: string) => void;
  onCancel: (id: string) => void;
  onEdit: (item: FollowUp) => void;
}

export function DashboardOverview({
  summary,
  upcoming,
  busyId,
  onComplete,
  onCancel,
  onEdit,
}: DashboardOverviewProps) {
  const stats = [
    {
      label: "Overdue",
      value: summary?.overdue_count ?? 0,
      icon: AlertCircle,
      tone: "text-rose-700 bg-rose-50 border-rose-200",
    },
    {
      label: "Due Today",
      value: summary?.due_today_count ?? 0,
      icon: Clock,
      tone: "text-amber-700 bg-amber-50 border-amber-200",
    },
    {
      label: "Pending",
      value: summary?.pending_count ?? 0,
      icon: CalendarCheck,
      tone: "text-indigo-700 bg-indigo-50 border-indigo-200",
    },
    {
      label: "Contacts",
      value: summary?.total_contacts ?? 0,
      icon: Users,
      tone: "text-slate-700 bg-slate-100 border-slate-200",
    },
    {
      label: "Pending Value",
      value: `₹${(summary?.pending_amount ?? 0).toLocaleString()}`,
      icon: IndianRupee,
      tone: "text-emerald-700 bg-emerald-50 border-emerald-200",
    },
  ];

  const sections: { title: string; items: FollowUp[]; emptyText: string; badgeClass: string }[] = [
    {
      title: "Overdue Follow-Ups",
      items: upcoming?.overdue ?? [],
      emptyText: "No overdue follow-ups.",
      badgeClass: "bg-rose-100 text-rose-800",
    },
    {
      title: "Due Today",
      items: upcoming?.today ?? [],
      emptyText: "Nothing scheduled for today.",
      badgeClass: "bg-amber-100 text-amber-800",
    },
    {
      title: "Upcoming",
      items: upcoming?.upcoming ?? [],
      emptyText: "No upcoming follow-ups yet. Paste a business note above to add one!",
      badgeClass: "bg-indigo-100 text-indigo-800",
    },
  ];

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        {stats.map((stat) => {
          const Icon = stat.icon;
          return (
            <div
              key={stat.label}
              className="bg-white rounded-xl border border-slate-200 p-4 shadow-2xs"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-medium text-slate-500">{stat.label}</span>
                <span className={`p-1.5 rounded-lg border ${stat.tone}`}>
                  <Icon className="h-3.5 w-3.5" />
                </span>
              </div>
              <div className="text-xl font-bold text-slate-900">{stat.value}</div>
            </div>
          );
        })}
      </div>

      {/* Buckets */}
      <div className="space-y-6">
        {sections.map((section) => (
          <section key={section.title} className="space-y-3">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-900">{section.title}</h3>
              <span
                className={`text-xs font-semibold px-2 py-0.5 rounded-full ${section.badgeClass}`}
              >
                {section.items.length}
              </span>
            </div>
            {section.items.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-300 bg-white/60 px-4 py-5 text-sm text-slate-500 text-center">
                {section.emptyText}
              </div>
            ) : (
              <div className="space-y-2.5">
                {section.items.map((item) => (
                  <FollowUpCard
                    key={item.id}
                    item={item}
                    busyId={busyId}
                    onComplete={onComplete}
                    onCancel={onCancel}
                    onEdit={onEdit}
                  />
                ))}
              </div>
            )}
          </section>
        ))}
      </div>
    </div>
  );
}
