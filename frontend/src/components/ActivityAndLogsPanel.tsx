"use client";

import { History, Cpu } from "lucide-react";
import type { Activity, ExtractionLog } from "@/types/api";

interface ActivityAndLogsPanelProps {
  activities: Activity[];
  extractionLogs: ExtractionLog[];
}

function formatTimestamp(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ActivityAndLogsPanel({
  activities,
  extractionLogs,
}: ActivityAndLogsPanelProps) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      {/* Audit Activities */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <div className="flex items-center gap-2">
          <History className="h-4 w-4 text-indigo-600" />
          <h3 className="text-sm font-semibold text-slate-900">Activity Audit Log</h3>
        </div>
        {activities.length === 0 ? (
          <p className="text-sm text-slate-500">No activity recorded yet.</p>
        ) : (
          <ul className="space-y-3">
            {activities.map((act) => (
              <li
                key={act.id}
                className="flex items-start justify-between gap-3 border-b border-slate-100 pb-2.5 last:border-0"
              >
                <div>
                  <span className="inline-block text-[11px] font-medium px-2 py-0.5 rounded bg-slate-100 text-slate-700 mb-1">
                    {act.type}
                  </span>
                  {act.correlation_id && (
                    <span className="ml-1.5 inline-block text-[10px] font-mono px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700">
                      {act.correlation_id}
                    </span>
                  )}
                  <p className="text-sm text-slate-700">{act.description}</p>
                </div>
                <span className="text-xs text-slate-400 shrink-0">
                  {formatTimestamp(act.created_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* AI Extraction Logs (AI Output vs Final Approved Output) */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-emerald-600" />
          <h3 className="text-sm font-semibold text-slate-900">
            AI Extraction Evaluation Logs
          </h3>
        </div>
        {extractionLogs.length === 0 ? (
          <p className="text-sm text-slate-500">No AI extractions recorded yet.</p>
        ) : (
          <div className="space-y-3">
            {extractionLogs.map((log) => (
              <div
                key={log.id}
                className="rounded-lg border border-slate-200 p-3 space-y-2 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-indigo-700">
                    {log.model.name} · {log.model.adapter}
                    {log.correlation_id ? ` · ${log.correlation_id}` : ""}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full font-medium ${
                      log.final_output
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-amber-50 text-amber-700"
                    }`}
                  >
                    {log.final_output ? "User Approved" : "Draft Only"}
                  </span>
                </div>
                <p className="text-slate-700 italic">&ldquo;{log.input_text}&rdquo;</p>
                <details className="text-slate-600">
                  <summary className="cursor-pointer font-medium hover:text-slate-900">
                    Compare AI Output vs Final Approved Output
                  </summary>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-2">
                    <pre className="p-2 bg-slate-900 text-sky-300 rounded overflow-x-auto text-[11px]">
                      {JSON.stringify(log.ai_output, null, 2)}
                    </pre>
                    <pre className="p-2 bg-slate-900 text-emerald-300 rounded overflow-x-auto text-[11px]">
                      {JSON.stringify(log.final_output, null, 2)}
                    </pre>
                  </div>
                </details>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
