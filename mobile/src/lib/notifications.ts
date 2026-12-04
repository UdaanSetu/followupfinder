import { Platform } from "react-native";
import * as Notifications from "expo-notifications";
import type { FollowUp } from "../types/api";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowAlert: true,
    shouldPlaySound: true,
    shouldSetBadge: true,
    shouldShowBanner: true,
    shouldShowList: true,
  }),
});

export async function requestNotificationPermission(): Promise<boolean> {
  if (Platform.OS === "web") {
    if (typeof Notification === "undefined") return false;
    if (Notification.permission === "granted") return true;
    const res = await Notification.requestPermission();
    return res === "granted";
  }

  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("followup-reminders", {
      name: "Follow-up Reminders",
      importance: Notifications.AndroidImportance.HIGH,
      vibrationPattern: [0, 250, 250, 250],
      lightColor: "#4F46E5",
    });
  }

  const existing = await Notifications.getPermissionsAsync();
  if (existing.status === "granted") {
    return true;
  }
  const requested = await Notifications.requestPermissionsAsync();
  return requested.status === "granted";
}

export async function syncLocalFollowUpReminders(
  followups: FollowUp[]
): Promise<number> {
  if (Platform.OS === "web") {
    return followups.filter(
      (item) =>
        item.followup.status === "pending" &&
        item.followup.required &&
        Boolean(item.followup.scheduled_at)
    ).length;
  }

  const granted = await requestNotificationPermission();
  if (!granted) return 0;

  // Replace previously scheduled local alarms so completed/cancelled items don't fire
  await Notifications.cancelAllScheduledNotificationsAsync();

  const now = Date.now();
  let scheduledCount = 0;

  for (const item of followups) {
    if (item.followup.status !== "pending" || !item.followup.required) continue;
    if (!item.followup.scheduled_at) continue;

    const targetMs = new Date(item.followup.scheduled_at).getTime();
    if (Number.isNaN(targetMs) || targetMs <= now + 5_000) continue;

    const contactName = item.contact?.name || "Contact";
    const actionLabel = item.followup.action || "follow up";
    const desc = item.event.description ? ` — ${item.event.description}` : "";

    await Notifications.scheduleNotificationAsync({
      content: {
        title: `Follow-up due: ${contactName}`,
        body: `Time to ${actionLabel}${desc}`,
        data: { followupId: item.id },
        sound: true,
      },
      trigger: {
        type: Notifications.SchedulableTriggerInputTypes.DATE,
        date: new Date(targetMs),
        channelId: "followup-reminders",
      },
    });
    scheduledCount += 1;
  }

  return scheduledCount;
}

export async function sendTestDeviceNotification(): Promise<boolean> {
  const granted = await requestNotificationPermission();
  if (!granted) return false;
  if (Platform.OS === "web") {
    new Notification("FollowUpFinder Reminders Active", {
      body: "Browser notifications are enabled for mobile preview!",
    });
    return true;
  }
  await Notifications.scheduleNotificationAsync({
    content: {
      title: "FollowUpFinder Reminders Active",
      body: "On-device Android follow-up notifications are enabled!",
    },
    trigger: null,
  });
  return true;
}
