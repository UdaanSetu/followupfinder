import React from "react";
import { Linking, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import type { FollowUp } from "../types/api";

interface FollowUpItemCardProps {
  item: FollowUp;
  busy: boolean;
  onComplete: (id: string) => void;
  onCancel: (id: string) => void;
}

function formatDate(iso: string | null): string {
  if (!iso) return "Not scheduled";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function FollowUpItemCard({
  item,
  busy,
  onComplete,
  onCancel,
}: FollowUpItemCardProps) {
  const isPending = item.followup.status === "pending";
  const phone = item.contact?.phone;

  function openDialer() {
    if (!phone) return;
    Linking.openURL(`tel:${phone.replace(/\s+/g, "")}`);
  }

  function openWhatsApp() {
    const cleanPhone = (phone || "").replace(/[^\d]/g, "");
    const msg = encodeURIComponent(
      `Hi ${item.contact?.name || ""}, following up regarding ${
        item.event.description || item.event.type || "our discussion"
      }.`
    );
    const url = cleanPhone
      ? `https://wa.me/${cleanPhone}?text=${msg}`
      : `https://wa.me/?text=${msg}`;
    Linking.openURL(url);
  }

  return (
    <View style={styles.card}>
      <View style={styles.topRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.name}>{item.contact?.name || "Unknown Contact"}</Text>
          {item.contact?.organization ? (
            <Text style={styles.org}>{item.contact.organization}</Text>
          ) : null}
        </View>
        <View style={[styles.badge, isPending ? styles.badgePending : styles.badgeDone]}>
          <Text style={styles.badgeText}>{item.followup.status}</Text>
        </View>
      </View>

      <Text style={styles.desc}>
        {(item.event.type || "event").toUpperCase()}
        {item.event.description ? ` · ${item.event.description}` : ""}
        {item.event.amount !== null && item.event.amount !== undefined
          ? ` (${item.event.currency || "INR"} ${item.event.amount.toLocaleString()})`
          : ""}
      </Text>

      <View style={styles.metaRow}>
        {item.event.status ? (
          <Text style={styles.metaPill}>Event: {item.event.status}</Text>
        ) : null}
        {item.followup.required ? (
          <Text style={styles.metaPill}>
            {item.followup.action || "action"} · {formatDate(item.followup.scheduled_at)}
          </Text>
        ) : null}
      </View>

      <View style={styles.actions}>
        {isPending && (
          <>
            <TouchableOpacity
              disabled={busy}
              onPress={() => onComplete(item.id)}
              style={styles.completeBtn}
            >
              <Ionicons name="checkmark" size={14} color="#fff" />
              <Text style={styles.completeBtnText}>Complete</Text>
            </TouchableOpacity>
            <TouchableOpacity
              disabled={busy}
              onPress={() => onCancel(item.id)}
              style={styles.outlineBtn}
            >
              <Text style={styles.outlineBtnText}>Cancel</Text>
            </TouchableOpacity>
          </>
        )}

        {phone ? (
          <TouchableOpacity onPress={openDialer} style={styles.outlineBtn}>
            <Ionicons name="call-outline" size={14} color="#334155" />
            <Text style={styles.outlineBtnText}>Call</Text>
          </TouchableOpacity>
        ) : null}

        <TouchableOpacity onPress={openWhatsApp} style={styles.waBtn}>
          <Ionicons name="logo-whatsapp" size={14} color="#15803D" />
          <Text style={styles.waBtnText}>WhatsApp</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: "#fff",
    borderRadius: 14,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    padding: 14,
    gap: 8,
  },
  topRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" },
  name: { fontSize: 15, fontWeight: "700", color: "#0F172A" },
  org: { fontSize: 12, color: "#64748B" },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 999 },
  badgePending: { backgroundColor: "#FEF3C7" },
  badgeDone: { backgroundColor: "#D1FAE5" },
  badgeText: { fontSize: 11, fontWeight: "700", color: "#1E293B" },
  desc: { fontSize: 13, color: "#334155" },
  metaRow: { flexDirection: "row", flexWrap: "wrap", gap: 6 },
  metaPill: {
    fontSize: 11,
    color: "#475569",
    backgroundColor: "#F1F5F9",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
  },
  actions: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 4 },
  completeBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: "#059669",
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
  },
  completeBtnText: { color: "#fff", fontSize: 12, fontWeight: "600" },
  outlineBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    borderWidth: 1,
    borderColor: "#CBD5E1",
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
  },
  outlineBtnText: { color: "#334155", fontSize: 12, fontWeight: "600" },
  waBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: "#DCFCE7",
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 8,
  },
  waBtnText: { color: "#15803D", fontSize: 12, fontWeight: "600" },
});
