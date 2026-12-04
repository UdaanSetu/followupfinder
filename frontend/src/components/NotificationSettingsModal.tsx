"use client";

import { useEffect, useState } from "react";
import { Bell, CheckCircle2, Copy, Mail, RefreshCw, Send, Smartphone, X } from "lucide-react";
import { api } from "@/lib/api";

interface NotificationSettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  onUpdated?: () => void;
}

export function NotificationSettingsModal({
  isOpen,
  onClose,
  onUpdated,
}: NotificationSettingsModalProps) {
  const [ntfyEnabled, setNtfyEnabled] = useState(false);
  const [ntfyTopic, setNtfyTopic] = useState("");
  const [emailEnabled, setEmailEnabled] = useState(false);
  const [emailAddress, setEmailAddress] = useState("");
  const [browserEnabled, setBrowserEnabled] = useState(false);
  const [remindBeforeMinutes, setRemindBeforeMinutes] = useState("15");
  const [smtpConfigured, setSmtpConfigured] = useState(false);

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    setFeedback(null);
    setError(null);
    setLoading(true);
    api
      .getNotificationSettings()
      .then((res) => {
        setNtfyEnabled(res.ntfy_enabled);
        setNtfyTopic(res.ntfy_topic || "");
        setEmailEnabled(res.email_enabled);
        setEmailAddress(res.email_address || "");
        setBrowserEnabled(res.browser_enabled);
        setRemindBeforeMinutes(String(res.remind_before_minutes));
        setSmtpConfigured(res.smtp_configured);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load notification settings.");
      })
      .finally(() => setLoading(false));
  }, [isOpen]);

  if (!isOpen) return null;

  function generateRandomTopic() {
    const rand = Math.random().toString(36).slice(2, 10);
    setNtfyTopic(`followupfinder-${rand}`);
  }

  async function enableBrowserPermission(checked: boolean) {
    setBrowserEnabled(checked);
    if (checked && typeof Notification !== "undefined" && Notification.permission !== "granted") {
      const perm = await Notification.requestPermission();
      if (perm !== "granted") {
        setBrowserEnabled(false);
        setError("Browser notification permission was blocked by your browser.");
      }
    }
  }

  async function saveCurrentSettings() {
    const minutes = Math.max(0, Math.min(1440, Number(remindBeforeMinutes) || 0));
    const res = await api.updateNotificationSettings({
      ntfy_enabled: ntfyEnabled,
      ntfy_topic: ntfyTopic.trim() || null,
      email_enabled: emailEnabled,
      email_address: emailAddress.trim() || null,
      browser_enabled: browserEnabled,
      remind_before_minutes: minutes,
    });
    setNtfyTopic(res.ntfy_topic || "");
    onUpdated?.();
    return res;
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setFeedback(null);
    setSaving(true);
    try {
      await saveCurrentSettings();
      setFeedback("Notification settings saved!");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSendTest() {
    setError(null);
    setFeedback(null);
    setTesting(true);
    try {
      await saveCurrentSettings();
      const res = await api.sendTestNotification();
      if (browserEnabled && typeof Notification !== "undefined" && Notification.permission === "granted") {
        new Notification("FollowUpFinder Test Alert", {
          body: "Laptop browser alerts are active!",
        });
      }
      const errEntries = Object.entries(res.errors || {});
      if (res.sent_channels.length > 0 && errEntries.length === 0) {
        setFeedback(`Test sent via: ${res.sent_channels.join(", ")}!`);
      } else if (errEntries.length > 0) {
        setError(errEntries.map(([k, v]) => `${k}: ${v}`).join(" | "));
      } else {
        setFeedback("Test complete.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send test alert.");
    } finally {
      setTesting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 backdrop-blur-xs p-4 overflow-y-auto">
      <div className="w-full max-w-lg bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden my-8">
        <div className="flex items-center justify-between px-6 py-4 bg-slate-50 border-b border-slate-200">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center">
              <Bell className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Automatic Reminder Notifications
              </h2>
              <p className="text-xs text-slate-500">
                100% free push alerts from your laptop backend directly to your phone.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading settings...</div>
        ) : (
          <form onSubmit={handleSave} className="p-6 space-y-4 max-h-[80vh] overflow-y-auto">
            {error && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-700">
                {error}
              </div>
            )}
            {feedback && (
              <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3.5 py-2.5 text-xs text-emerald-700 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>{feedback}</span>
              </div>
            )}

            {/* Mobile Push via Free ntfy app */}
            <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Smartphone className="h-4 w-4 text-indigo-600" />
                  <span className="text-sm font-semibold text-slate-900">
                    Mobile Phone Push (ntfy — 100% Free)
                  </span>
                </div>
                <input
                  type="checkbox"
                  checked={ntfyEnabled}
                  onChange={(e) => setNtfyEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
              </div>

              <ol className="text-xs text-slate-600 list-decimal list-inside space-y-1">
                <li>
                  Install the free <strong>ntfy</strong> app on your Android/iOS phone.
                </li>
                <li>
                  Tap <strong>+</strong> in the app and subscribe to this private topic name:
                </li>
              </ol>

              <div className="flex items-center gap-2">
                <input
                  type="text"
                  value={ntfyTopic}
                  onChange={(e) => setNtfyTopic(e.target.value)}
                  placeholder="followupfinder-yourtopic"
                  className="flex-1 px-3 py-1.5 bg-white border border-slate-300 rounded-lg text-sm font-mono"
                />
                <button
                  type="button"
                  onClick={() => navigator.clipboard?.writeText(ntfyTopic)}
                  title="Copy topic"
                  className="p-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-600"
                >
                  <Copy className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={generateRandomTopic}
                  title="Generate new secret topic"
                  className="p-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-600"
                >
                  <RefreshCw className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Laptop Browser Alert */}
            <div className="rounded-xl border border-slate-200 p-4 flex items-center justify-between">
              <div>
                <div className="text-sm font-semibold text-slate-900">
                  Laptop Browser Popup Alerts
                </div>
                <p className="text-xs text-slate-500">
                  Shows desktop notifications when this tab is open.
                </p>
              </div>
              <input
                type="checkbox"
                checked={browserEnabled}
                onChange={(e) => enableBrowserPermission(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-indigo-600"
              />
            </div>

            {/* Email Alerts */}
            <div className="rounded-xl border border-slate-200 p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Mail className="h-4 w-4 text-slate-600" />
                  <span className="text-sm font-semibold text-slate-900">
                    Automatic Email Reminders
                  </span>
                </div>
                <input
                  type="checkbox"
                  checked={emailEnabled}
                  onChange={(e) => setEmailEnabled(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
              </div>
              <input
                type="email"
                value={emailAddress}
                onChange={(e) => setEmailAddress(e.target.value)}
                placeholder="you@gmail.com"
                className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-sm"
              />
              {!smtpConfigured && (
                <p className="text-[11px] text-amber-700">
                  Note: To send emails, add free Gmail/GoDaddy <code>SMTP_HOST</code>,{" "}
                  <code>SMTP_USER</code>, and <code>SMTP_PASSWORD</code> to your root{" "}
                  <code>.env</code> file.
                </p>
              )}
            </div>

            {/* Lead Time */}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Remind Me Before Scheduled Time (minutes)
              </label>
              <select
                value={remindBeforeMinutes}
                onChange={(e) => setRemindBeforeMinutes(e.target.value)}
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
              >
                <option value="0">At exact scheduled time (0 mins)</option>
                <option value="15">15 minutes before</option>
                <option value="30">30 minutes before</option>
                <option value="60">1 hour before</option>
                <option value="180">3 hours before</option>
              </select>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={handleSendTest}
                disabled={testing}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-indigo-300 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-semibold cursor-pointer"
              >
                <Send className="h-3.5 w-3.5" />
                {testing ? "Sending..." : "Save & Send Test to Phone"}
              </button>

              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-medium text-slate-700"
                >
                  Close
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer"
                >
                  {saving ? "Saving..." : "Save Settings"}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
