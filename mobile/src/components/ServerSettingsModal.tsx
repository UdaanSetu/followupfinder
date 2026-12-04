import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { DEFAULT_API_URL, getApiBaseUrl, mobileApi, setApiBaseUrl } from "../lib/api";
import { sendTestDeviceNotification } from "../lib/notifications";

interface ServerSettingsModalProps {
  visible: boolean;
  onClose: () => void;
  onUrlUpdated?: (url: string) => void;
}

export function ServerSettingsModal({
  visible,
  onClose,
  onUrlUpdated,
}: ServerSettingsModalProps) {
  const [url, setUrl] = useState("");
  const [testing, setTesting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  useEffect(() => {
    if (visible) {
      setStatusMessage(null);
      getApiBaseUrl().then(setUrl);
    }
  }, [visible]);

  async function handleSaveAndTest() {
    if (!url.trim()) return;
    setTesting(true);
    setStatusMessage(null);
    try {
      const saved = await setApiBaseUrl(url);
      setUrl(saved);
      const health = await mobileApi.health();
      setStatusMessage(
        `Connected! DB: ${health.database}, AI: ${health.ai_service?.status || "unknown"}`
      );
      onUrlUpdated?.(saved);
    } catch (err) {
      setStatusMessage(
        err instanceof Error ? `Saved URL, but check failed: ${err.message}` : "Failed to connect."
      );
    } finally {
      setTesting(false);
    }
  }

  async function handleTestNotification() {
    const ok = await sendTestDeviceNotification();
    setStatusMessage(
      ok
        ? "Test notification sent to this Android device!"
        : "Notification permission denied. Enable notifications in Android Settings."
    );
  }

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.card}>
          <Text style={styles.title}>Backend Server &amp; Device Settings</Text>
          <Text style={styles.subtitle}>
            Point to your GoDaddy HTTPS API URL (anywhere) or laptop LAN IP (same Wi-Fi).
          </Text>

          <Text style={styles.label}>FastAPI Backend URL</Text>
          <TextInput
            value={url}
            onChangeText={setUrl}
            autoCapitalize="none"
            autoCorrect={false}
            placeholder="https://api.yourdomain.com"
            style={styles.input}
          />

          <View style={styles.presets}>
            <TouchableOpacity
              onPress={() => setUrl("http://10.0.2.2:8002")}
              style={styles.presetChip}
            >
              <Text style={styles.presetText}>Emulator (10.0.2.2)</Text>
            </TouchableOpacity>
            <TouchableOpacity
              onPress={() => setUrl(DEFAULT_API_URL)}
              style={styles.presetChip}
            >
              <Text style={styles.presetText}>Default LAN</Text>
            </TouchableOpacity>
          </View>

          {statusMessage && (
            <View style={styles.statusBox}>
              <Text style={styles.statusText}>{statusMessage}</Text>
            </View>
          )}

          <TouchableOpacity
            onPress={handleSaveAndTest}
            disabled={testing}
            style={styles.primaryBtn}
          >
            {testing ? (
              <ActivityIndicator color="#fff" />
            ) : (
              <Text style={styles.primaryBtnText}>Save &amp; Test Connection</Text>
            )}
          </TouchableOpacity>

          <TouchableOpacity onPress={handleTestNotification} style={styles.secondaryBtn}>
            <Text style={styles.secondaryBtnText}>Test On-Device Notification</Text>
          </TouchableOpacity>

          <TouchableOpacity onPress={onClose} style={styles.closeBtn}>
            <Text style={styles.closeBtnText}>Close</Text>
          </TouchableOpacity>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(15, 23, 42, 0.55)",
    justifyContent: "center",
    padding: 20,
  },
  card: {
    backgroundColor: "#fff",
    borderRadius: 16,
    padding: 20,
    gap: 10,
  },
  title: { fontSize: 18, fontWeight: "700", color: "#0F172A" },
  subtitle: { fontSize: 13, color: "#64748B", marginBottom: 4 },
  label: { fontSize: 12, fontWeight: "600", color: "#334155" },
  input: {
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    color: "#0F172A",
  },
  presets: { flexDirection: "row", gap: 8, flexWrap: "wrap" },
  presetChip: {
    backgroundColor: "#F1F5F9",
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 999,
  },
  presetText: { fontSize: 12, color: "#334155", fontWeight: "500" },
  statusBox: {
    backgroundColor: "#EEF2FF",
    borderRadius: 10,
    padding: 10,
  },
  statusText: { fontSize: 12, color: "#312E81" },
  primaryBtn: {
    backgroundColor: "#4F46E5",
    borderRadius: 10,
    paddingVertical: 12,
    alignItems: "center",
    marginTop: 4,
  },
  primaryBtnText: { color: "#fff", fontWeight: "600", fontSize: 14 },
  secondaryBtn: {
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 10,
    paddingVertical: 11,
    alignItems: "center",
  },
  secondaryBtnText: { color: "#1E293B", fontWeight: "600", fontSize: 13 },
  closeBtn: { paddingVertical: 8, alignItems: "center" },
  closeBtnText: { color: "#64748B", fontWeight: "600", fontSize: 13 },
});
