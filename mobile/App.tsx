import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  AppState,
  Modal,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { AuthView } from "./src/components/AuthView";
import { FollowUpItemCard } from "./src/components/FollowUpItemCard";
import { ReviewModal } from "./src/components/ReviewModal";
import { ServerSettingsModal } from "./src/components/ServerSettingsModal";
import { getStoredToken, mobileApi, setStoredToken } from "./src/lib/api";
import { startFlow } from "./src/lib/telemetry";
import { syncLocalFollowUpReminders } from "./src/lib/notifications";
import type {
  AIExtractDraftResponse,
  Contact,
  DashboardSummary,
  FollowUp,
  HealthStatus,
  UpcomingFollowUps,
  User,
} from "./src/types/api";

type TabId = "overview" | "followups" | "contacts";

export default function App() {
  return (
    <SafeAreaProvider>
      <MainApp />
    </SafeAreaProvider>
  );
}

function MainApp() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [tab, setTab] = useState<TabId>("overview");

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [upcoming, setUpcoming] = useState<UpcomingFollowUps | null>(null);
  const [followups, setFollowups] = useState<FollowUp[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [scheduledAlertsCount, setScheduledAlertsCount] = useState(0);

  const [noteInput, setNoteInput] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const [reviewOpen, setReviewOpen] = useState(false);
  const [reviewMode, setReviewMode] = useState<"ai_draft" | "manual">("ai_draft");
  const [aiDraft, setAiDraft] = useState<AIExtractDraftResponse | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [statusOpen, setStatusOpen] = useState(false);
  const [checkingHealth, setCheckingHealth] = useState(false);
  const [healthError, setHealthError] = useState<string | null>(null);

  const loadHealth = useCallback(async () => {
    setCheckingHealth(true);
    try {
      const h = await mobileApi.health();
      setHealth(h);
      setHealthError(null);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Backend unreachable");
    } finally {
      setCheckingHealth(false);
    }
  }, []);

  const loadData = useCallback(async () => {
    const [sumRes, upcRes, fupRes, conRes] = await Promise.all([
      mobileApi.getDashboardSummary(),
      mobileApi.getUpcomingFollowUps(),
      mobileApi.listFollowUps({ limit: 50 }),
      mobileApi.listContacts(100),
    ]);
    setSummary(sumRes);
    setUpcoming(upcRes);
    setFollowups(fupRes.items);
    setContacts(conRes.items);
    const count = await syncLocalFollowUpReminders(fupRes.items).catch(() => 0);
    setScheduledAlertsCount(count);
  }, []);

  useEffect(() => {
    loadHealth();
    getStoredToken()
      .then((token) => {
        if (!token) return null;
        return mobileApi.getMe();
      })
      .then((me) => setUser(me))
      .catch(async () => {
        await setStoredToken(null);
        setUser(null);
      })
      .finally(() => setCheckingSession(false));
  }, [loadHealth]);

  useEffect(() => {
    if (!user) return;
    loadData().catch(() => {});
    const timer = setInterval(() => {
      loadHealth().catch(() => {});
    }, 30000);
    const sub = AppState.addEventListener("change", (nextState) => {
      if (nextState === "active") {
        loadHealth().catch(() => {});
      }
    });
    return () => {
      clearInterval(timer);
      sub.remove();
    };
  }, [user, loadData, loadHealth]);

  async function handleRefresh() {
    setRefreshing(true);
    try {
      await Promise.all([loadHealth(), loadData()]);
    } finally {
      setRefreshing(false);
    }
  }

  async function handleExtract() {
    const text = noteInput.trim();
    if (!text) return;
    startFlow();
    setExtractError(null);
    setExtracting(true);
    try {
      const draft = await mobileApi.extractNoteDraft(text);
      setAiDraft(draft);
      setReviewMode("ai_draft");
      setReviewOpen(true);
    } catch (err) {
      setExtractError(
        err instanceof Error ? err.message : "AI extraction failed. Use Add Manually."
      );
    } finally {
      setExtracting(false);
    }
  }

  async function handleComplete(id: string) {
    setBusyId(id);
    try {
      await mobileApi.completeFollowUp(id);
      await loadData();
    } finally {
      setBusyId(null);
    }
  }

  async function handleCancel(id: string) {
    setBusyId(id);
    try {
      await mobileApi.cancelFollowUp(id);
      await loadData();
    } finally {
      setBusyId(null);
    }
  }

  async function handleLogout() {
    await setStoredToken(null);
    setUser(null);
  }

  if (checkingSession) {
    return (
      <SafeAreaView style={styles.centered}>
        <StatusBar style="dark" />
        <ActivityIndicator size="large" color="#4F46E5" />
      </SafeAreaView>
    );
  }

  if (!user) {
    return (
      <SafeAreaView style={styles.safe}>
        <StatusBar style="dark" />
        <AuthView onAuthenticated={setUser} />
      </SafeAreaView>
    );
  }

  const dbOk = health?.database === "connected";
  const aiOk = health?.ai_service?.status === "ok";

  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar style="dark" />

      {/* Header */}
      <View style={styles.header}>
        <View style={{ flex: 1 }}>
          <Text style={styles.brand}>FollowUpFinder</Text>
          <TouchableOpacity onPress={() => setStatusOpen(true)} style={styles.statusPill}>
            <View style={[styles.statusDot, dbOk && aiOk ? styles.dotOk : styles.dotErr]} />
            <Text style={styles.statusLine}>
              DB: {dbOk ? "Connected" : "Offline"} · AI: {aiOk ? "Ready" : "Offline"} ·{" "}
              {scheduledAlertsCount} alarms
            </Text>
            <Ionicons name="chevron-forward" size={12} color="#64748B" />
          </TouchableOpacity>
        </View>
        <View style={styles.headerActions}>
          <TouchableOpacity onPress={() => setStatusOpen(true)} style={styles.iconBtn}>
            <Ionicons
              name={dbOk && aiOk ? "pulse-outline" : "warning-outline"}
              size={20}
              color={dbOk && aiOk ? "#16A34A" : "#D97706"}
            />
          </TouchableOpacity>
          <TouchableOpacity onPress={() => setSettingsOpen(true)} style={styles.iconBtn}>
            <Ionicons name="settings-outline" size={20} color="#334155" />
          </TouchableOpacity>
          <TouchableOpacity onPress={handleLogout} style={styles.iconBtn}>
            <Ionicons name="log-out-outline" size={20} color="#334155" />
          </TouchableOpacity>
        </View>
      </View>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={handleRefresh} />}
      >
        {/* AI Note Capture */}
        <View style={styles.captureCard}>
          <View style={styles.captureTop}>
            <Text style={styles.captureTitle}>Capture Note with AI</Text>
            <TouchableOpacity
              onPress={() => {
                startFlow();
                setAiDraft(null);
                setReviewMode("manual");
                setReviewOpen(true);
              }}
            >
              <Text style={styles.manualLink}>+ Manual</Text>
            </TouchableOpacity>
          </View>

          <TextInput
            value={noteInput}
            onChangeText={setNoteInput}
            multiline
            numberOfLines={3}
            placeholder="Rahul from ABC Technologies gave ₹50,000 quotation. Call tomorrow."
            style={styles.noteInput}
          />

          {extractError && <Text style={styles.errorText}>{extractError}</Text>}

          <View style={styles.captureFooter}>
            <TouchableOpacity
              onPress={() =>
                setNoteInput(
                  "Rahul from ABC Technologies gave us a quotation of ₹50,000 for website development. Call him tomorrow."
                )
              }
              style={styles.sampleChip}
            >
              <Text style={styles.sampleText}>Fill Sample</Text>
            </TouchableOpacity>

            <TouchableOpacity
              onPress={handleExtract}
              disabled={extracting || !noteInput.trim()}
              style={[
                styles.extractBtn,
                (extracting || !noteInput.trim()) && styles.extractBtnDisabled,
              ]}
            >
              {extracting ? (
                <ActivityIndicator color="#fff" size="small" />
              ) : (
                <>
                  <Ionicons name="sparkles" size={16} color="#fff" />
                  <Text style={styles.extractBtnText}>Extract &amp; Review</Text>
                </>
              )}
            </TouchableOpacity>
          </View>
        </View>

        {/* Tab Bar */}
        <View style={styles.tabBar}>
          {(
            [
              ["overview", "Overview"],
              ["followups", `All (${followups.length})`],
              ["contacts", `Contacts (${contacts.length})`],
            ] as [TabId, string][]
          ).map(([id, label]) => (
            <TouchableOpacity
              key={id}
              onPress={() => setTab(id)}
              style={[styles.tabBtn, tab === id && styles.tabBtnActive]}
            >
              <Text style={[styles.tabText, tab === id && styles.tabTextActive]}>{label}</Text>
            </TouchableOpacity>
          ))}
        </View>

        {tab === "overview" && (
          <View style={styles.sectionStack}>
            <View style={styles.kpiRow}>
              <View style={styles.kpiBox}>
                <Text style={styles.kpiLabel}>Overdue</Text>
                <Text style={[styles.kpiValue, { color: "#E11D48" }]}>
                  {summary?.overdue_count ?? 0}
                </Text>
              </View>
              <View style={styles.kpiBox}>
                <Text style={styles.kpiLabel}>Today</Text>
                <Text style={[styles.kpiValue, { color: "#D97706" }]}>
                  {summary?.due_today_count ?? 0}
                </Text>
              </View>
              <View style={styles.kpiBox}>
                <Text style={styles.kpiLabel}>Pending</Text>
                <Text style={[styles.kpiValue, { color: "#4F46E5" }]}>
                  {summary?.pending_count ?? 0}
                </Text>
              </View>
              <View style={styles.kpiBox}>
                <Text style={styles.kpiLabel}>Value</Text>
                <Text style={[styles.kpiValue, { color: "#059669", fontSize: 15 }]}>
                  ₹{(summary?.pending_amount ?? 0).toLocaleString()}
                </Text>
              </View>
            </View>

            <Text style={styles.listHeading}>
              Overdue &amp; Upcoming ({(upcoming?.overdue.length || 0) + (upcoming?.today.length || 0) + (upcoming?.upcoming.length || 0)})
            </Text>
            {[...(upcoming?.overdue || []), ...(upcoming?.today || []), ...(upcoming?.upcoming || [])]
              .length === 0 ? (
              <Text style={styles.emptyText}>No pending follow-ups. Add one above!</Text>
            ) : (
              [
                ...(upcoming?.overdue || []),
                ...(upcoming?.today || []),
                ...(upcoming?.upcoming || []),
              ].map((item) => (
                <FollowUpItemCard
                  key={item.id}
                  item={item}
                  busy={busyId === item.id}
                  onComplete={handleComplete}
                  onCancel={handleCancel}
                />
              ))
            )}
          </View>
        )}

        {tab === "followups" && (
          <View style={styles.sectionStack}>
            {followups.length === 0 ? (
              <Text style={styles.emptyText}>No follow-ups saved yet.</Text>
            ) : (
              followups.map((item) => (
                <FollowUpItemCard
                  key={item.id}
                  item={item}
                  busy={busyId === item.id}
                  onComplete={handleComplete}
                  onCancel={handleCancel}
                />
              ))
            )}
          </View>
        )}

        {tab === "contacts" && (
          <View style={styles.sectionStack}>
            {contacts.length === 0 ? (
              <Text style={styles.emptyText}>No contacts yet.</Text>
            ) : (
              contacts.map((c) => (
                <View key={c.id} style={styles.contactCard}>
                  <Text style={styles.contactName}>{c.name}</Text>
                  {c.organization ? (
                    <Text style={styles.contactMeta}>{c.organization}</Text>
                  ) : null}
                  {c.phone ? <Text style={styles.contactMeta}>{c.phone}</Text> : null}
                  {c.email ? <Text style={styles.contactMeta}>{c.email}</Text> : null}
                </View>
              ))
            )}
          </View>
        )}
      </ScrollView>

      <ReviewModal
        visible={reviewOpen}
        mode={reviewMode}
        aiDraft={aiDraft}
        contacts={contacts}
        onClose={() => setReviewOpen(false)}
        onSaved={async () => {
          if (reviewMode === "ai_draft") setNoteInput("");
          await loadData();
        }}
      />

      <ServerSettingsModal
        visible={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onUrlUpdated={() => handleRefresh()}
      />

      <Modal
        visible={statusOpen}
        animationType="fade"
        transparent
        onRequestClose={() => setStatusOpen(false)}
      >
        <View style={styles.modalBackdrop}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Live Service Status</Text>

            <View style={styles.serviceRow}>
              <Text style={styles.serviceLabel}>Backend API</Text>
              <Text style={[styles.serviceValue, health ? styles.okText : styles.errText]}>
                {health ? "UP" : "UNREACHABLE"}
              </Text>
            </View>
            <View style={styles.serviceRow}>
              <Text style={styles.serviceLabel}>MongoDB</Text>
              <Text style={[styles.serviceValue, dbOk ? styles.okText : styles.errText]}>
                {health?.database || (healthError ? "unreachable" : "unknown")}
              </Text>
            </View>
            <View style={styles.serviceRow}>
              <Text style={styles.serviceLabel}>AI Model (Qwen3-0.6B)</Text>
              <Text style={[styles.serviceValue, aiOk ? styles.okText : styles.errText]}>
                {aiOk ? "READY" : health?.ai_service?.status || "unreachable"}
              </Text>
            </View>

            {(healthError || health?.ai_service?.detail) && (
              <Text style={styles.diagText}>
                {healthError || health?.ai_service?.detail}
              </Text>
            )}

            <TouchableOpacity
              onPress={() => loadHealth()}
              disabled={checkingHealth}
              style={styles.refreshBtn}
            >
              {checkingHealth ? (
                <ActivityIndicator color="#fff" size="small" />
              ) : (
                <Text style={styles.refreshBtnText}>Check All Services</Text>
              )}
            </TouchableOpacity>

            <TouchableOpacity
              onPress={() => {
                setStatusOpen(false);
                setSettingsOpen(true);
              }}
              style={styles.secondaryBtn}
            >
              <Text style={styles.secondaryBtnText}>Open Server URL Settings</Text>
            </TouchableOpacity>

            <TouchableOpacity onPress={() => setStatusOpen(false)} style={styles.closeBtn}>
              <Text style={styles.closeBtnText}>Close</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#F8FAFC" },
  centered: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: "#F8FAFC" },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: "#fff",
    borderBottomWidth: 1,
    borderBottomColor: "#E2E8F0",
  },
  brand: { fontSize: 18, fontWeight: "700", color: "#0F172A" },
  statusPill: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    marginTop: 2,
  },
  statusDot: { width: 7, height: 7, borderRadius: 4 },
  dotOk: { backgroundColor: "#16A34A" },
  dotErr: { backgroundColor: "#DC2626" },
  statusLine: { fontSize: 11, color: "#64748B" },
  headerActions: { flexDirection: "row", gap: 6 },
  iconBtn: { padding: 8, borderRadius: 10, backgroundColor: "#F1F5F9" },
  scroll: { flex: 1 },
  scrollContent: { padding: 14, gap: 14, paddingBottom: 30 },
  captureCard: {
    backgroundColor: "#fff",
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "#C7D2FE",
    padding: 14,
    gap: 10,
  },
  captureTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  captureTitle: { fontSize: 14, fontWeight: "700", color: "#0F172A" },
  manualLink: { fontSize: 13, fontWeight: "600", color: "#4F46E5" },
  noteInput: {
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 12,
    padding: 10,
    minHeight: 74,
    textAlignVertical: "top",
    fontSize: 14,
    color: "#0F172A",
  },
  errorText: { fontSize: 12, color: "#B91C1C" },
  captureFooter: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  sampleChip: { backgroundColor: "#F1F5F9", paddingHorizontal: 10, paddingVertical: 6, borderRadius: 999 },
  sampleText: { fontSize: 12, color: "#475569", fontWeight: "600" },
  extractBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "#4F46E5",
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: 10,
  },
  extractBtnDisabled: { opacity: 0.5 },
  extractBtnText: { color: "#fff", fontSize: 13, fontWeight: "700" },
  tabBar: { flexDirection: "row", gap: 8 },
  tabBtn: {
    flex: 1,
    backgroundColor: "#fff",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    paddingVertical: 9,
    borderRadius: 10,
    alignItems: "center",
  },
  tabBtnActive: { backgroundColor: "#4F46E5", borderColor: "#4F46E5" },
  tabText: { fontSize: 12, fontWeight: "600", color: "#475569" },
  tabTextActive: { color: "#fff" },
  sectionStack: { gap: 10 },
  kpiRow: { flexDirection: "row", gap: 8 },
  kpiBox: {
    flex: 1,
    backgroundColor: "#fff",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 12,
    padding: 10,
  },
  kpiLabel: { fontSize: 11, color: "#64748B", fontWeight: "600" },
  kpiValue: { fontSize: 18, fontWeight: "700", marginTop: 2 },
  listHeading: { fontSize: 13, fontWeight: "700", color: "#334155", marginTop: 4 },
  emptyText: { textAlign: "center", color: "#64748B", fontSize: 13, paddingVertical: 20 },
  contactCard: {
    backgroundColor: "#fff",
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    padding: 12,
    gap: 2,
  },
  contactName: { fontSize: 15, fontWeight: "700", color: "#0F172A" },
  contactMeta: { fontSize: 12, color: "#64748B" },
  modalBackdrop: {
    flex: 1,
    backgroundColor: "rgba(15, 23, 42, 0.55)",
    justifyContent: "center",
    padding: 20,
  },
  modalCard: {
    backgroundColor: "#fff",
    borderRadius: 16,
    padding: 18,
    gap: 10,
  },
  modalTitle: { fontSize: 17, fontWeight: "700", color: "#0F172A", marginBottom: 4 },
  serviceRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: "#F1F5F9",
  },
  serviceLabel: { fontSize: 13, fontWeight: "600", color: "#334155" },
  serviceValue: { fontSize: 13, fontWeight: "700" },
  okText: { color: "#16A34A" },
  errText: { color: "#DC2626" },
  diagText: {
    fontSize: 12,
    color: "#B91C1C",
    backgroundColor: "#FEF2F2",
    padding: 8,
    borderRadius: 8,
  },
  refreshBtn: {
    backgroundColor: "#4F46E5",
    borderRadius: 10,
    paddingVertical: 11,
    alignItems: "center",
    marginTop: 4,
  },
  refreshBtnText: { color: "#fff", fontWeight: "700", fontSize: 13 },
  secondaryBtn: {
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 10,
    paddingVertical: 10,
    alignItems: "center",
  },
  secondaryBtnText: { color: "#1E293B", fontWeight: "600", fontSize: 13 },
  closeBtn: { paddingVertical: 6, alignItems: "center" },
  closeBtnText: { color: "#64748B", fontWeight: "600", fontSize: 13 },
});
