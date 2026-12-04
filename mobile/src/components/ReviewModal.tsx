import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { mobileApi } from "../lib/api";
import {
  EVENT_STATUSES,
  EVENT_TYPES,
  FOLLOWUP_ACTIONS,
  type AIExtractDraftResponse,
  type Contact,
  type EventStatus,
  type EventType,
  type FollowUpApproveRequest,
} from "../types/api";

interface ReviewModalProps {
  visible: boolean;
  mode: "ai_draft" | "manual";
  aiDraft: AIExtractDraftResponse | null;
  contacts: Contact[];
  onClose: () => void;
  onSaved: () => Promise<void> | void;
}

function formatEditableDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

function parseEditableDateToIso(val: string): string | null {
  const cleaned = val.trim();
  if (!cleaned) return null;
  const normalized = cleaned.includes(" ") ? cleaned.replace(" ", "T") : cleaned;
  const parsed = new Date(normalized);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toISOString();
}

export function ReviewModal({
  visible,
  mode,
  aiDraft,
  contacts,
  onClose,
  onSaved,
}: ReviewModalProps) {
  const [selectedContactId, setSelectedContactId] = useState("");
  const [contactName, setContactName] = useState("");
  const [contactOrg, setContactOrg] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [contactEmail, setContactEmail] = useState("");

  const [eventType, setEventType] = useState<string>("quotation");
  const [eventStatus, setEventStatus] = useState<string>("completed");
  const [eventDescription, setEventDescription] = useState("");
  const [eventAmount, setEventAmount] = useState("");
  const [eventCurrency, setEventCurrency] = useState("INR");

  const [followupRequired, setFollowupRequired] = useState(true);
  const [followupAction, setFollowupAction] = useState<string>("call");
  const [scheduledInput, setScheduledInput] = useState("");
  const [dateExpression, setDateExpression] = useState("");
  const [showRawJson, setShowRawJson] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!visible) return;
    setError(null);
    setShowRawJson(false);

    if (mode === "ai_draft" && aiDraft) {
      const { draft } = aiDraft;
      const m = draft.matched_contact;
      setSelectedContactId(draft.matched_contact_id || "");
      setContactName(m?.name || draft.contact.name || "");
      setContactOrg(m?.organization || draft.contact.organization || "");
      setContactPhone(m?.phone || "");
      setContactEmail(m?.email || "");

      setEventType(draft.event.type || "other");
      setEventStatus(draft.event.status || "completed");
      setEventDescription(draft.event.description || "");
      setEventAmount(
        draft.event.amount !== null && draft.event.amount !== undefined
          ? String(draft.event.amount)
          : ""
      );
      setEventCurrency(draft.event.currency || "INR");

      setFollowupRequired(draft.followup.required);
      setFollowupAction(draft.followup.action || "call");
      setScheduledInput(formatEditableDate(draft.followup.scheduled_at));
      setDateExpression(draft.followup.date_expression || "");
    } else {
      setSelectedContactId("");
      setContactName("");
      setContactOrg("");
      setContactPhone("");
      setContactEmail("");
      setEventType("quotation");
      setEventStatus("completed");
      setEventDescription("");
      setEventAmount("");
      setEventCurrency("INR");
      setFollowupRequired(true);
      setFollowupAction("call");
      setScheduledInput("");
      setDateExpression("");
    }
  }, [visible, mode, aiDraft]);

  function handlePickContact(contact: Contact | null) {
    if (!contact) {
      setSelectedContactId("");
      return;
    }
    setSelectedContactId(contact.id);
    setContactName(contact.name);
    setContactOrg(contact.organization || "");
    setContactPhone(contact.phone || "");
    setContactEmail(contact.email || "");
  }

  async function handleSubmit() {
    setError(null);
    if (!selectedContactId && !contactName.trim()) {
      setError("Please enter or select a contact name.");
      return;
    }
    const parsedAmount = eventAmount.trim() ? Number(eventAmount.trim()) : null;
    if (parsedAmount !== null && (Number.isNaN(parsedAmount) || parsedAmount < 0)) {
      setError("Amount must be a valid number.");
      return;
    }
    const isoScheduled = followupRequired ? parseEditableDateToIso(scheduledInput) : null;
    if (followupRequired && scheduledInput.trim() && !isoScheduled) {
      setError("Invalid date format. Use YYYY-MM-DD HH:MM (e.g. 2026-12-03 10:00).");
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
        action: followupRequired ? followupAction || "call" : null,
        scheduled_at: isoScheduled,
        date_expression: followupRequired ? dateExpression.trim() || null : null,
        status: followupRequired ? "pending" : "not_required",
      },
      original_text: mode === "ai_draft" ? aiDraft?.input_text || null : null,
    };

    setSubmitting(true);
    try {
      if (mode === "ai_draft") {
        await mobileApi.approveFollowUp(payload);
      } else {
        await mobileApi.createFollowUp(payload);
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
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      <View style={styles.container}>
        <View style={styles.header}>
          <View>
            <Text style={styles.headerTitle}>
              {mode === "ai_draft" ? "Review AI Extraction" : "New Follow-Up"}
            </Text>
            {mode === "ai_draft" && aiDraft && (
              <Text style={styles.headerSubtitle}>
                {aiDraft.model.name} · Edit before saving to MongoDB
              </Text>
            )}
          </View>
          <TouchableOpacity onPress={onClose} style={styles.closeIcon}>
            <Ionicons name="close" size={24} color="#475569" />
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.body} contentContainerStyle={styles.bodyContent}>
          {mode === "ai_draft" && aiDraft && (
            <View style={styles.quoteBox}>
              <Text style={styles.quoteLabel}>ORIGINAL NOTE</Text>
              <Text style={styles.quoteText}>&ldquo;{aiDraft.input_text}&rdquo;</Text>
            </View>
          )}

          {error && (
            <View style={styles.errorBox}>
              <Text style={styles.errorText}>{error}</Text>
            </View>
          )}

          {/* Contact */}
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>1. Contact</Text>
            {contacts.length > 0 && (
              <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRow}>
                <TouchableOpacity
                  onPress={() => handlePickContact(null)}
                  style={[styles.chip, !selectedContactId && styles.chipActive]}
                >
                  <Text style={[styles.chipText, !selectedContactId && styles.chipTextActive]}>
                    + New / Auto-match
                  </Text>
                </TouchableOpacity>
                {contacts.map((c) => (
                  <TouchableOpacity
                    key={c.id}
                    onPress={() => handlePickContact(c)}
                    style={[styles.chip, selectedContactId === c.id && styles.chipActive]}
                  >
                    <Text
                      style={[
                        styles.chipText,
                        selectedContactId === c.id && styles.chipTextActive,
                      ]}
                    >
                      {c.name}
                    </Text>
                  </TouchableOpacity>
                ))}
              </ScrollView>
            )}

            <Text style={styles.label}>Name *</Text>
            <TextInput
              value={contactName}
              onChangeText={setContactName}
              placeholder="Rahul Sharma"
              style={styles.input}
            />

            <Text style={styles.label}>Organization</Text>
            <TextInput
              value={contactOrg}
              onChangeText={setContactOrg}
              placeholder="ABC Technologies"
              style={styles.input}
            />

            <View style={styles.twoCol}>
              <View style={styles.col}>
                <Text style={styles.label}>Phone</Text>
                <TextInput
                  value={contactPhone}
                  onChangeText={setContactPhone}
                  keyboardType="phone-pad"
                  placeholder="+91..."
                  style={styles.input}
                />
              </View>
              <View style={styles.col}>
                <Text style={styles.label}>Email</Text>
                <TextInput
                  value={contactEmail}
                  onChangeText={setContactEmail}
                  keyboardType="email-address"
                  autoCapitalize="none"
                  placeholder="rahul@..."
                  style={styles.input}
                />
              </View>
            </View>
          </View>

          {/* Event */}
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>2. Business Event</Text>
            <Text style={styles.label}>Event Type</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRow}>
              {EVENT_TYPES.slice(0, 8).map((t) => (
                <TouchableOpacity
                  key={t}
                  onPress={() => setEventType(t)}
                  style={[styles.chip, eventType === t && styles.chipActive]}
                >
                  <Text style={[styles.chipText, eventType === t && styles.chipTextActive]}>
                    {t}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>

            <Text style={styles.label}>Event Status</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRow}>
              {EVENT_STATUSES.map((s) => (
                <TouchableOpacity
                  key={s}
                  onPress={() => setEventStatus(s)}
                  style={[styles.chip, eventStatus === s && styles.chipActive]}
                >
                  <Text style={[styles.chipText, eventStatus === s && styles.chipTextActive]}>
                    {s}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>

            <Text style={styles.label}>Description</Text>
            <TextInput
              value={eventDescription}
              onChangeText={setEventDescription}
              placeholder="Website development"
              style={styles.input}
            />

            <View style={styles.twoCol}>
              <View style={styles.col}>
                <Text style={styles.label}>Amount</Text>
                <TextInput
                  value={eventAmount}
                  onChangeText={setEventAmount}
                  keyboardType="numeric"
                  placeholder="50000"
                  style={styles.input}
                />
              </View>
              <View style={styles.col}>
                <Text style={styles.label}>Currency</Text>
                <TextInput
                  value={eventCurrency}
                  onChangeText={setEventCurrency}
                  placeholder="INR"
                  style={styles.input}
                />
              </View>
            </View>
          </View>

          {/* Next Follow-up */}
          <View style={styles.section}>
            <View style={styles.switchRow}>
              <Text style={styles.sectionTitle}>3. Next Follow-Up Action</Text>
              <Switch value={followupRequired} onValueChange={setFollowupRequired} />
            </View>

            {followupRequired && (
              <>
                <Text style={styles.label}>Action</Text>
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  style={styles.chipRow}
                >
                  {FOLLOWUP_ACTIONS.map((a) => (
                    <TouchableOpacity
                      key={a}
                      onPress={() => setFollowupAction(a)}
                      style={[styles.chip, followupAction === a && styles.chipActive]}
                    >
                      <Text
                        style={[
                          styles.chipText,
                          followupAction === a && styles.chipTextActive,
                        ]}
                      >
                        {a}
                      </Text>
                    </TouchableOpacity>
                  ))}
                </ScrollView>

                <Text style={styles.label}>Scheduled Date &amp; Time (YYYY-MM-DD HH:MM)</Text>
                <TextInput
                  value={scheduledInput}
                  onChangeText={setScheduledInput}
                  placeholder="2026-12-03 10:00"
                  style={styles.input}
                />

                <Text style={styles.label}>Date Expression</Text>
                <TextInput
                  value={dateExpression}
                  onChangeText={setDateExpression}
                  placeholder="tomorrow"
                  style={styles.input}
                />
              </>
            )}
          </View>

          {mode === "ai_draft" && aiDraft && (
            <View>
              <TouchableOpacity
                onPress={() => setShowRawJson((p) => !p)}
                style={styles.rawToggle}
              >
                <Text style={styles.rawToggleText}>
                  {showRawJson ? "Hide Raw AI JSON" : "Show Raw AI JSON"}
                </Text>
              </TouchableOpacity>
              {showRawJson && (
                <Text style={styles.rawJson}>
                  {JSON.stringify(aiDraft.ai_output, null, 2)}
                </Text>
              )}
            </View>
          )}
        </ScrollView>

        <View style={styles.footer}>
          <TouchableOpacity onPress={onClose} style={styles.cancelBtn}>
            <Text style={styles.cancelBtnText}>Cancel</Text>
          </TouchableOpacity>
          <TouchableOpacity
            onPress={handleSubmit}
            disabled={submitting}
            style={styles.saveBtn}
          >
            {submitting ? (
              <ActivityIndicator color="#fff" />
            ) : (
              <Text style={styles.saveBtnText}>
                {mode === "ai_draft" ? "Approve & Save" : "Save Follow-up"}
              </Text>
            )}
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#F8FAFC" },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 18,
    paddingTop: 18,
    paddingBottom: 14,
    backgroundColor: "#fff",
    borderBottomWidth: 1,
    borderBottomColor: "#E2E8F0",
  },
  headerTitle: { fontSize: 18, fontWeight: "700", color: "#0F172A" },
  headerSubtitle: { fontSize: 12, color: "#64748B", marginTop: 2 },
  closeIcon: { padding: 4 },
  body: { flex: 1 },
  bodyContent: { padding: 16, gap: 14, paddingBottom: 30 },
  quoteBox: {
    backgroundColor: "#EEF2FF",
    borderWidth: 1,
    borderColor: "#C7D2FE",
    borderRadius: 12,
    padding: 12,
  },
  quoteLabel: { fontSize: 10, fontWeight: "700", color: "#4338CA", marginBottom: 4 },
  quoteText: { fontSize: 13, color: "#1E1B4B" },
  errorBox: {
    backgroundColor: "#FEF2F2",
    borderWidth: 1,
    borderColor: "#FECACA",
    borderRadius: 10,
    padding: 10,
  },
  errorText: { fontSize: 13, color: "#B91C1C" },
  section: {
    backgroundColor: "#fff",
    borderRadius: 14,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    padding: 14,
    gap: 8,
  },
  sectionTitle: { fontSize: 13, fontWeight: "700", color: "#334155" },
  switchRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  label: { fontSize: 12, fontWeight: "600", color: "#475569", marginTop: 2 },
  input: {
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 10,
    paddingHorizontal: 11,
    paddingVertical: 9,
    fontSize: 14,
    color: "#0F172A",
    backgroundColor: "#fff",
  },
  twoCol: { flexDirection: "row", gap: 10 },
  col: { flex: 1, gap: 4 },
  chipRow: { flexDirection: "row", marginVertical: 2 },
  chip: {
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
    marginRight: 6,
    backgroundColor: "#F8FAFC",
  },
  chipActive: { backgroundColor: "#4F46E5", borderColor: "#4F46E5" },
  chipText: { fontSize: 12, color: "#334155", fontWeight: "500" },
  chipTextActive: { color: "#fff" },
  rawToggle: { paddingVertical: 8, alignItems: "center" },
  rawToggleText: { fontSize: 12, color: "#4F46E5", fontWeight: "600" },
  rawJson: {
    backgroundColor: "#0F172A",
    color: "#6EE7B7",
    padding: 12,
    borderRadius: 10,
    fontSize: 11,
    fontFamily: "monospace",
  },
  footer: {
    flexDirection: "row",
    gap: 10,
    padding: 14,
    backgroundColor: "#fff",
    borderTopWidth: 1,
    borderTopColor: "#E2E8F0",
  },
  cancelBtn: {
    flex: 1,
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: "center",
  },
  cancelBtnText: { color: "#334155", fontWeight: "600" },
  saveBtn: {
    flex: 2,
    backgroundColor: "#4F46E5",
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: "center",
  },
  saveBtnText: { color: "#fff", fontWeight: "700" },
});
