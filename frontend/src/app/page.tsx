"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity as ActivityIcon,
  Bell,
  LayoutDashboard,
  ListTodo,
  LogOut,
  Plus,
  Search,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { ActivityAndLogsPanel } from "@/components/ActivityAndLogsPanel";
import { AuthScreen } from "@/components/AuthScreen";
import { ContactsPanel } from "@/components/ContactsPanel";
import { DashboardOverview } from "@/components/DashboardOverview";
import { FollowUpCard } from "@/components/FollowUpCard";
import { FollowUpReviewModal } from "@/components/FollowUpReviewModal";
import { NotificationSettingsModal } from "@/components/NotificationSettingsModal";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import {
  clearActiveFlow,
  consumePopupReviewDurationMs,
  createTraceContext,
  emitFrontendSpan,
  getActiveFlowId,
  markPopupOpened,
  toUnixNanoString,
} from "@/lib/telemetry.ts";
import type {
  AIExtractDraftResponse,
  Activity,
  Contact,
  DashboardSummary,
  ExtractionLog,
  FollowUp,
  HealthStatus,
  SearchResponse,
  UpcomingFollowUps,
  User,
} from "@/types/api";

type TabId = "overview" | "followups" | "contacts" | "logs";

const SAMPLE_NOTES = [
  "Rahul from ABC Technologies gave us a quotation of ₹50,000 for website development. Call him tomorrow.",
  "Met with Neha from XYZ Corp. She wants a demo next Tuesday.",
];

export default function HomePage() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [statusFilter, setStatusFilter] = useState<string>("all");

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [upcoming, setUpcoming] = useState<UpcomingFollowUps | null>(null);
  const [followups, setFollowups] = useState<FollowUp[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [extractionLogs, setExtractionLogs] = useState<ExtractionLog[]>([]);

  const [noteInput, setNoteInput] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState<"ai_draft" | "manual" | "edit">("ai_draft");
  const [aiDraft, setAiDraft] = useState<AIExtractDraftResponse | null>(null);
  const [editingFollowUp, setEditingFollowUp] = useState<FollowUp | null>(null);

  const [busyId, setBusyId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<SearchResponse | null>(null);
  const [notifModalOpen, setNotifModalOpen] = useState(false);

  const loadHealth = useCallback(async () => {
    try {
      const h = await api.health();
      setHealth(h);
    } catch {
      setHealth(null);
    }
  }, []);

  const loadWorkspaceData = useCallback(async () => {
    const [sumRes, upcRes, fupRes, conRes] = await Promise.all([
      api.getDashboardSummary(),
      api.getUpcomingFollowUps(),
      api.listFollowUps({
        status: statusFilter === "all" ? undefined : statusFilter,
        limit: 50,
      }),
      api.listContacts({ limit: 100 }),
    ]);
    setSummary(sumRes);
    setUpcoming(upcRes);
    setFollowups(fupRes.items);
    setContacts(conRes.items);
  }, [statusFilter]);

  const loadLogsData = useCallback(async () => {
    const [actRes, logRes] = await Promise.all([
      api.listActivities(1, 30),
      api.listExtractionLogs(1, 20),
    ]);
    setActivities(actRes.items);
    setExtractionLogs(logRes.items);
  }, []);

  useEffect(() => {
    loadHealth();
    if (typeof window !== "undefined" && window.location.hash) {
      const hashParams = new URLSearchParams(window.location.hash.slice(1));
      const oauthToken = hashParams.get("oauth_token");
      const oauthError = hashParams.get("oauth_error");
      if (oauthToken || oauthError) {
        window.history.replaceState(null, "", window.location.pathname + window.location.search);
      }
      if (oauthError) {
        setAuthError(oauthError);
      }
      if (oauthToken) {
        setStoredToken(oauthToken);
      }
    }

    const token = getStoredToken();
    if (!token) {
      setCheckingSession(false);
      return;
    }
    api
      .getMe()
      .then((me) => setUser(me))
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => setCheckingSession(false));
  }, [loadHealth]);

  useEffect(() => {
    if (user) {
      loadWorkspaceData().catch(() => {});
    }
  }, [user, loadWorkspaceData]);

  useEffect(() => {
    if (user && activeTab === "logs") {
      loadLogsData().catch(() => {});
    }
  }, [user, activeTab, loadLogsData]);

  async function handleExtractWithAI(e: React.FormEvent) {
    e.preventDefault();
    const text = noteInput.trim();
    if (!text) return;

    setExtractError(null);
    setExtracting(true);
    try {
      const draftResponse = await api.extractNoteDraft(text);
      setAiDraft(draftResponse);
      setEditingFollowUp(null);
      setModalMode("ai_draft");
      markPopupOpened();
      setModalOpen(true);
    } catch (err) {
      setExtractError(
        err instanceof Error
          ? err.message
          : "Could not extract note from AI service. You can still use 'Add Manually'."
      );
    } finally {
      setExtracting(false);
    }
  }

  function handleOpenManual() {
    clearActiveFlow();
    setAiDraft(null);
    setEditingFollowUp(null);
    setModalMode("manual");
    markPopupOpened();
    setModalOpen(true);
  }

  function handleOpenEdit(item: FollowUp) {
    setAiDraft(null);
    setEditingFollowUp(item);
    setModalMode("edit");
    setModalOpen(true);
  }

  async function handleComplete(id: string) {
    setBusyId(id);
    try {
      await api.completeFollowUp(id);
      await loadWorkspaceData();
    } finally {
      setBusyId(null);
    }
  }

  async function handleCancel(id: string) {
    setBusyId(id);
    try {
      await api.cancelFollowUp(id);
      await loadWorkspaceData();
    } finally {
      setBusyId(null);
    }
  }

  async function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) {
      setSearchResults(null);
      return;
    }
    const res = await api.search(q);
    setSearchResults(res);
  }

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setSearchResults(null);
  }

  if (checkingSession) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
        Loading FollowUpFinder...
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={(u) => setUser(u)} initialError={authError} />;
  }

  const aiReady = health?.ai_service?.status === "ok";
  const dbReady = health?.database === "connected";

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200">
        <div className="max-w-6xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-base font-bold text-slate-900 leading-tight">
                FollowUpFinder
              </h1>
              <div className="flex items-center gap-2 text-[11px] text-slate-500">
                <span className="inline-flex items-center gap-1">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      dbReady ? "bg-emerald-500" : "bg-rose-500"
                    }`}
                  />
                  MongoDB
                </span>
                <span>·</span>
                <span className="inline-flex items-center gap-1">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      aiReady ? "bg-emerald-500" : "bg-amber-500"
                    }`}
                  />
                  AI {aiReady ? "Ready" : "Offline"}
                </span>
              </div>
            </div>
          </div>

          <form onSubmit={handleSearchSubmit} className="flex-1 max-w-sm">
            <div className="relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  if (!e.target.value.trim()) setSearchResults(null);
                }}
                placeholder="Search contacts or notes (e.g. Rahul)..."
                className="w-full pl-9 pr-8 py-1.5 bg-slate-100 border border-slate-200 rounded-lg text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => {
                    setSearchQuery("");
                    setSearchResults(null);
                  }}
                  className="absolute right-2.5 top-2 text-slate-400 hover:text-slate-700"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
          </form>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setNotifModalOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-indigo-200 bg-indigo-50 text-xs font-medium text-indigo-700 hover:bg-indigo-100 cursor-pointer"
            >
              <Bell className="h-3.5 w-3.5" />
              Reminders
            </button>
            <span className="text-xs font-medium text-slate-600 hidden sm:inline">
              {user.name}
            </span>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-medium text-slate-600 hover:bg-slate-100 cursor-pointer"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 py-6 space-y-6">
        {/* AI Note Extractor Box */}
        <section className="bg-white rounded-2xl border border-indigo-200/80 shadow-xs p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Capture Business Note with AI
              </h2>
              <p className="text-xs text-slate-500">
                AI extracts details into an editable popup form—nothing is saved to MongoDB until
                you review and click Submit.
              </p>
            </div>
            <button
              type="button"
              onClick={handleOpenManual}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Manually
            </button>
          </div>

          <form onSubmit={handleExtractWithAI} className="space-y-3">
            <textarea
              rows={3}
              value={noteInput}
              onChange={(e) => setNoteInput(e.target.value)}
              placeholder='Example: "Rahul from ABC Technologies gave us a quotation of ₹50,000 for website development. Call him tomorrow."'
              className="w-full px-3.5 py-2.5 border border-slate-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />

            {extractError && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3.5 py-2 text-xs text-rose-700">
                {extractError}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-slate-400">Try sample:</span>
                {SAMPLE_NOTES.map((sample, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setNoteInput(sample)}
                    className="text-[11px] px-2.5 py-1 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-600 cursor-pointer"
                  >
                    Sample {idx + 1}
                  </button>
                ))}
              </div>

              <button
                type="submit"
                disabled={extracting || !noteInput.trim()}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-medium shadow-xs cursor-pointer"
              >
                <Sparkles className="h-4 w-4" />
                {extracting ? "Extracting with AI..." : "Extract & Review Popup"}
              </button>
            </div>
          </form>
        </section>

        {/* Search Results Banner */}
        {searchResults && (
          <section className="bg-white rounded-xl border border-indigo-200 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-900">
                Search results for &ldquo;{searchResults.query}&rdquo; (
                {searchResults.contacts.length} contacts, {searchResults.followups.length}{" "}
                follow-ups)
              </h3>
              <button
                type="button"
                onClick={() => {
                  setSearchQuery("");
                  setSearchResults(null);
                }}
                className="text-xs text-indigo-600 hover:underline"
              >
                Clear search
              </button>
            </div>
            <div className="space-y-2">
              {searchResults.followups.map((item) => (
                <FollowUpCard
                  key={item.id}
                  item={item}
                  busyId={busyId}
                  onComplete={handleComplete}
                  onCancel={handleCancel}
                  onEdit={handleOpenEdit}
                />
              ))}
            </div>
          </section>
        )}

        {/* Navigation Tabs */}
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-2">
          {[
            { id: "overview", label: "Overview", icon: LayoutDashboard },
            { id: "followups", label: "All Follow-Ups", icon: ListTodo },
            { id: "contacts", label: `Contacts (${contacts.length})`, icon: Users },
            { id: "logs", label: "Activity & AI Logs", icon: ActivityIcon },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id as TabId)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm font-medium transition cursor-pointer ${
                  active
                    ? "bg-indigo-600 text-white shadow-2xs"
                    : "text-slate-600 hover:bg-slate-200/70"
                }`}
              >
                <Icon className="h-4 w-4" />
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Tab Views */}
        {activeTab === "overview" && (
          <DashboardOverview
            summary={summary}
            upcoming={upcoming}
            busyId={busyId}
            onComplete={handleComplete}
            onCancel={handleCancel}
            onEdit={handleOpenEdit}
          />
        )}

        {activeTab === "followups" && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-1.5">
              {["all", "pending", "completed", "cancelled", "not_required"].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setStatusFilter(st)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize cursor-pointer ${
                    statusFilter === st
                      ? "bg-slate-900 text-white"
                      : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  {st.replace("_", " ")}
                </button>
              ))}
            </div>
            {followups.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
                No follow-ups match this filter.
              </div>
            ) : (
              <div className="space-y-2.5">
                {followups.map((item) => (
                  <FollowUpCard
                    key={item.id}
                    item={item}
                    busyId={busyId}
                    onComplete={handleComplete}
                    onCancel={handleCancel}
                    onEdit={handleOpenEdit}
                  />
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === "contacts" && (
          <ContactsPanel contacts={contacts} onRefresh={loadWorkspaceData} />
        )}

        {activeTab === "logs" && (
          <ActivityAndLogsPanel activities={activities} extractionLogs={extractionLogs} />
        )}
      </main>

      {/* Auto-Filled AI Popup Review / Manual / Edit Modal */}
      <FollowUpReviewModal
        isOpen={modalOpen}
        mode={modalMode}
        aiDraft={aiDraft}
        editingFollowUp={editingFollowUp}
        contacts={contacts}
        onClose={() => {
          const reviewMs = consumePopupReviewDurationMs();
          const flowId = getActiveFlowId();
          if (reviewMs !== null) {
            const nowMs = Date.now();
            const ctx = createTraceContext();
            emitFrontendSpan({
              name: "UI: Popup Review Cancelled",
              traceId: ctx.traceId,
              spanId: ctx.spanId,
              startTimeUnixNano: toUnixNanoString(nowMs - reviewMs),
              endTimeUnixNano: toUnixNanoString(nowMs),
              statusCode: 200,
              attributes: {
                ...(flowId ? { "flow.id": flowId } : {}),
                "flow.step": "3_popup_validate_cancelled",
                "ui.modal_mode": modalMode,
                "ui.review_duration_ms": reviewMs,
              },
            });
            clearActiveFlow();
          }
          setModalOpen(false);
        }}
        onSaved={async () => {
          const reviewMs = consumePopupReviewDurationMs();
          const flowId = getActiveFlowId();
          if (reviewMs !== null) {
            const nowMs = Date.now();
            const ctx = createTraceContext();
            emitFrontendSpan({
              name: "UI: Popup Validated by User",
              traceId: ctx.traceId,
              spanId: ctx.spanId,
              startTimeUnixNano: toUnixNanoString(nowMs - reviewMs),
              endTimeUnixNano: toUnixNanoString(nowMs),
              statusCode: 200,
              attributes: {
                ...(flowId ? { "flow.id": flowId } : {}),
                "flow.step": "3_popup_validate",
                "ui.modal_mode": modalMode,
                "ui.review_duration_ms": reviewMs,
              },
            });
          }
          clearActiveFlow();
          if (modalMode === "ai_draft") {
            setNoteInput("");
          }
          await loadWorkspaceData();
        }}
      />

      <NotificationSettingsModal
        isOpen={notifModalOpen}
        onClose={() => setNotifModalOpen(false)}
      />
    </div>
  );
}
