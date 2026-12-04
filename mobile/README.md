# FollowUpFinder Android App (`mobile/`)

React Native + Expo (TypeScript) Android app that connects to your FastAPI Main Backend (`backend/`) and schedules native on-device Android follow-up reminders.

## Features
- **Sign In / Register** against `/api/auth/login` & `/api/auth/register`
- **Configurable Backend Server URL** right inside the app (works on local Wi-Fi LAN IP or your public GoDaddy HTTPS domain from anywhere)
- **AI Note Capture + Popup Review Modal** (`POST /api/followups/extract` → auto-filled editable form → `POST /api/followups/approve`)
- **On-Device Android Notifications (`expo-notifications`)**: schedules local reminders automatically for pending follow-ups at `scheduled_at` (works offline!)
- **1-Tap Phone Dialer (`tel:`) & 1-Tap WhatsApp (`https://wa.me/...`)**

## Run Immediately on Your Android Phone (Expo Go)

```bash
cd mobile
npm install
npx expo start --tunnel
```

Scan the QR code in the **Expo Go** app on Android (works from anywhere over mobile data with `--tunnel`). In the app, tap **Server URL** and enter your public backend URL (e.g. `https://api.yourdomain.com`) or your laptop's LAN IP (`http://<LAN_IP>:8002`) when on the same Wi-Fi.

## Build an Installable Android `.apk`

```bash
cd mobile
npx eas-cli login
npx eas-cli build -p android --profile preview
```

Expo's free cloud build outputs a downloadable `.apk` link that you can install directly on any Android phone!
