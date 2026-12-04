import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import { getApiBaseUrl, mobileApi, setStoredToken } from "../lib/api";
import { startFlow } from "../lib/telemetry";
import type { User } from "../types/api";
import { ServerSettingsModal } from "./ServerSettingsModal";

WebBrowser.maybeCompleteAuthSession();

interface AuthViewProps {
  onAuthenticated: (user: User) => void;
}

export function AuthView({ onAuthenticated }: AuthViewProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState(true);
  const [publicSignupEnabled, setPublicSignupEnabled] = useState(true);
  const [backendStatus, setBackendStatus] = useState<"checking" | "online" | "offline">("checking");
  const [currentUrl, setCurrentUrl] = useState("");

  const loadProviders = useCallback(async () => {
    setBackendStatus("checking");
    const baseUrl = await getApiBaseUrl();
    setCurrentUrl(baseUrl);
    try {
      const res = await mobileApi.getAuthProviders();
      setGoogleEnabled(res.google_enabled);
      setPublicSignupEnabled(res.public_signup_enabled);
      if (!res.public_signup_enabled) {
        setMode("login");
      }
      setBackendStatus("online");
    } catch {
      setBackendStatus("offline");
    }
  }, []);

  useEffect(() => {
    loadProviders();
  }, [loadProviders]);

  async function handleGoogleSignIn() {
    startFlow();
    setError(null);
    setGoogleLoading(true);
    try {
      const baseUrl = await getApiBaseUrl();
      const redirectUrl = Linking.createURL("auth");
      const authUrl = `${baseUrl}/api/auth/google/login?platform=mobile&mobile_redirect=${encodeURIComponent(
        redirectUrl
      )}`;
      const result = await WebBrowser.openAuthSessionAsync(authUrl, redirectUrl);
      if (result.type === "success" && result.url) {
        const hashIndex = result.url.indexOf("#");
        const fragment = hashIndex >= 0 ? result.url.slice(hashIndex + 1) : "";
        const params = new URLSearchParams(fragment);
        const oauthError = params.get("oauth_error");
        const oauthToken = params.get("oauth_token");
        if (oauthError) {
          setError(`Google Sign-In failed: ${oauthError}`);
          return;
        }
        if (oauthToken) {
          await setStoredToken(oauthToken);
          const me = await mobileApi.getMe();
          onAuthenticated(me);
          return;
        }
      }
      if (result.type !== "cancel" && result.type !== "dismiss") {
        setError("Google Sign-In did not complete. Check Server URL & redirect URI.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Sign-In failed.");
    } finally {
      setGoogleLoading(false);
    }
  }

  async function handleSubmit() {
    startFlow();
    setError(null);
    setLoading(true);
    try {
      if (mode === "register") {
        await mobileApi.register({ name: name.trim(), email: email.trim(), password });
      }
      const res = await mobileApi.login({ email: email.trim(), password });
      await setStoredToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <View style={styles.topBar}>
          <TouchableOpacity onPress={loadProviders} style={styles.statusChip}>
            <View
              style={[
                styles.statusDot,
                backendStatus === "online"
                  ? styles.dotOk
                  : backendStatus === "offline"
                    ? styles.dotErr
                    : styles.dotWarn,
              ]}
            />
            <Text style={styles.statusChipText}>
              {backendStatus === "online"
                ? "Backend Online"
                : backendStatus === "offline"
                  ? "Backend Unreachable"
                  : "Checking Server..."}
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            onPress={() => setSettingsOpen(true)}
            style={styles.serverBtn}
          >
            <Ionicons name="server-outline" size={16} color="#4F46E5" />
            <Text style={styles.serverBtnText}>Server URL</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.card}>
          <View style={styles.brandRow}>
            <View style={styles.logoBox}>
              <Ionicons name="sparkles" size={22} color="#fff" />
            </View>
            <View>
              <Text style={styles.title}>FollowUpFinder</Text>
              <Text style={styles.subtitle}>Android Business Follow-Up App</Text>
            </View>
          </View>

          {publicSignupEnabled && (
            <View style={styles.tabs}>
              <TouchableOpacity
                onPress={() => {
                  setMode("login");
                  setError(null);
                }}
                style={[styles.tab, mode === "login" && styles.tabActive]}
              >
                <Text style={[styles.tabText, mode === "login" && styles.tabTextActive]}>
                  Sign In
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={() => {
                  setMode("register");
                  setError(null);
                }}
                style={[styles.tab, mode === "register" && styles.tabActive]}
              >
                <Text style={[styles.tabText, mode === "register" && styles.tabTextActive]}>
                  Create Account
                </Text>
              </TouchableOpacity>
            </View>
          )}

          {error && (
            <View style={styles.errorBox}>
              <Text style={styles.errorText}>{error}</Text>
            </View>
          )}

          {mode === "register" && (
            <View style={styles.field}>
              <Text style={styles.label}>Full Name</Text>
              <TextInput
                value={name}
                onChangeText={setName}
                placeholder="Anand Kumar"
                style={styles.input}
              />
            </View>
          )}

          <View style={styles.field}>
            <Text style={styles.label}>Email</Text>
            <TextInput
              value={email}
              onChangeText={setEmail}
              keyboardType="email-address"
              autoCapitalize="none"
              placeholder="anand@example.com"
              style={styles.input}
            />
          </View>

          <View style={styles.field}>
            <Text style={styles.label}>Password</Text>
            <TextInput
              value={password}
              onChangeText={setPassword}
              secureTextEntry
              placeholder={mode === "register" ? "At least 8 characters" : "Password"}
              style={styles.input}
            />
          </View>

          <TouchableOpacity
            onPress={handleSubmit}
            disabled={loading}
            style={styles.submitBtn}
          >
            {loading ? (
              <ActivityIndicator color="#fff" />
            ) : (
              <Text style={styles.submitText}>
                {mode === "login" ? "Sign In" : "Create Account & Sign In"}
              </Text>
            )}
          </TouchableOpacity>

          {googleEnabled && (
            <>
              <View style={styles.dividerRow}>
                <View style={styles.dividerLine} />
                <Text style={styles.dividerText}>OR</Text>
                <View style={styles.dividerLine} />
              </View>

              <TouchableOpacity
                onPress={handleGoogleSignIn}
                disabled={googleLoading}
                style={styles.googleBtn}
              >
                {googleLoading ? (
                  <ActivityIndicator color="#0F172A" />
                ) : (
                  <>
                    <Ionicons name="logo-google" size={18} color="#EA4335" />
                    <Text style={styles.googleBtnText}>Continue with Google</Text>
                  </>
                )}
              </TouchableOpacity>

              {/^http:\/\/(10\.|172\.|192\.168\.)/.test(currentUrl) && (
                <Text style={styles.oauthHint}>
                  Tip: Google OAuth requires your public HTTPS URL or USB adb reverse (`http://localhost:8002`). On plain Wi-Fi LAN IP (`{currentUrl}`), use Email Sign In / Create Account.
                </Text>
              )}
            </>
          )}
        </View>
      </ScrollView>

      <ServerSettingsModal
        visible={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onUrlUpdated={() => loadProviders()}
      />
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#F8FAFC" },
  scroll: { flexGrow: 1, justifyContent: "center", padding: 20 },
  topBar: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 14,
  },
  statusChip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "#fff",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: 999,
  },
  statusDot: { width: 8, height: 8, borderRadius: 4 },
  dotOk: { backgroundColor: "#16A34A" },
  dotWarn: { backgroundColor: "#F59E0B" },
  dotErr: { backgroundColor: "#DC2626" },
  statusChipText: { fontSize: 12, fontWeight: "600", color: "#334155" },
  serverBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: "#EEF2FF",
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 999,
  },
  serverBtnText: { color: "#4F46E5", fontSize: 13, fontWeight: "600" },
  card: {
    backgroundColor: "#fff",
    borderRadius: 20,
    padding: 22,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    gap: 14,
  },
  brandRow: { flexDirection: "row", alignItems: "center", gap: 12 },
  logoBox: {
    width: 44,
    height: 44,
    borderRadius: 12,
    backgroundColor: "#4F46E5",
    alignItems: "center",
    justifyContent: "center",
  },
  title: { fontSize: 20, fontWeight: "700", color: "#0F172A" },
  subtitle: { fontSize: 12, color: "#64748B" },
  tabs: {
    flexDirection: "row",
    backgroundColor: "#F1F5F9",
    borderRadius: 12,
    padding: 4,
  },
  tab: { flex: 1, paddingVertical: 8, alignItems: "center", borderRadius: 9 },
  tabActive: { backgroundColor: "#fff" },
  tabText: { fontSize: 13, fontWeight: "600", color: "#64748B" },
  tabTextActive: { color: "#0F172A" },
  errorBox: {
    backgroundColor: "#FEF2F2",
    borderColor: "#FECACA",
    borderWidth: 1,
    borderRadius: 10,
    padding: 10,
  },
  errorText: { color: "#B91C1C", fontSize: 13 },
  field: { gap: 4 },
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
  submitBtn: {
    backgroundColor: "#4F46E5",
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: "center",
    marginTop: 4,
  },
  submitText: { color: "#fff", fontWeight: "700", fontSize: 14 },
  dividerRow: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: 2 },
  dividerLine: { flex: 1, height: 1, backgroundColor: "#E2E8F0" },
  dividerText: { fontSize: 11, color: "#94A3B8", fontWeight: "700" },
  googleBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    borderWidth: 1,
    borderColor: "#CBD5E1",
    backgroundColor: "#fff",
    borderRadius: 12,
    paddingVertical: 12,
  },
  googleBtnText: { color: "#0F172A", fontWeight: "700", fontSize: 14 },
  oauthHint: { fontSize: 11, color: "#64748B", lineHeight: 16 },
});
