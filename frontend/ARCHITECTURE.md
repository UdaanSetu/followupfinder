# FollowUpFinder Frontend — Architecture & High-Level Design

> **Service:** `followupfinder-frontend` (`frontend/src/app/page.tsx`)  
> **Git Branch:** `feature/frontend` (and unified `master` / `develop` / `feature/setup-infrastructure`)  
> **CI/CD Pipeline:** `FollowUpFinder-Frontend-CI` (`Jenkinsfile.frontend`) → Docker Hub `docker.io/aditya1961/followupfinder-frontend` → ArgoCD `followupfinder-frontend`  
> **Runtime:** Node `22-alpine` Next.js 15 Standalone (`server.js`, non-root `node` UID `1000`, read-only rootfs), Port `3000`

---

## 1. Component & Telemetry Architecture

```mermaid
flowchart LR
    USER["Browser User (:3000)"] --> UI["Next.js App Router (src/app/page.tsx)<br/>AuthScreen + Dashboard + Capture + FollowUpReviewModal"]
    UI -->|"buildRequestTraceHeaders()<br/>traceparent, X-Flow-ID, X-Flow-Step, X-Correlation-ID"| API["Backend API (http://localhost:8002 or API_URL)"]
    UI -->|"Client Workflow Spans (kind: 3 CLIENT)<br/>POST /api/telemetry"| PROXY["Next.js Server Route<br/>src/app/api/telemetry/route.ts"]
    PROXY -->|"OTLP HTTP JSON<br/>OTEL_EXPORTER_OTLP_ENDPOINT"| TEMPO["Grafana Tempo (:4318/v1/traces)"]
```

---

## 2. Key Frontend Modules

| Path | Responsibility |
| --- | --- |
| `src/app/page.tsx` | Main workspace state: auth session recovery, AI capture vs `+ Manual`, modal trigger, dashboard refresh, activity/extraction logs |
| `src/components/AuthScreen.tsx` | Queries `/api/auth/providers` live to render Google OAuth Sign-In (`google_enabled`), email Sign-In, and Register tab (`public_signup_enabled`) |
| `src/components/FollowUpReviewModal.tsx` | Auto-filled popup modal separating `event.status` and `followup.status`, supporting edits before MongoDB save (`approve` vs `create`) |
| `src/components/DashboardOverview.tsx`, `FollowUpCard.tsx` | Summary KPIs, Overdue/Today/Upcoming follow-up lists, complete/cancel/edit actions |
| `src/components/ContactsPanel.tsx`, `ActivityAndLogsPanel.tsx`, `NotificationSettingsModal.tsx` | Contacts directory, audit activity + AI evaluation log viewer (`ai_output` vs `final_output`), ntfy/reminder configuration |
| `src/lib/api.ts` | Fetch client injecting `Authorization`, `X-Correlation-ID`, `X-Flow-ID`, `X-Flow-Step`, `traceparent`, plus browser span timing (`emitFrontendSpan`) |
| `src/lib/telemetry.ts` & `src/app/api/telemetry/route.ts` | Generates W3C `traceparent`, tracks workflow step timing (`1_login`, `2_ai_extract`, `3_popup_validate`, `3_manual_submit`, `4_approve_save`), redacts sensitive keys, and forwards browser spans server-side to Tempo |
| `tests/frontend.test.ts` | Node native TypeScript unit tests verifying domain constants and API client/header behavior |

---

## 3. Production Build & Kubernetes Design

* **Multi-stage Docker Build (`frontend/Dockerfile`):** Uses `node:22-alpine` `deps` → `builder` (`NEXT_PUBLIC_API_URL` build arg) → minimal `runner` (`output: "standalone"` in `next.config.ts`) running as non-root `USER node`.
* **Security & Resilience (`deployment/helm/followupfinder-frontend/`):** `readOnlyRootFilesystem: true` with `/tmp` `emptyDir`, `allowPrivilegeEscalation: false`, dropped capabilities, `NetworkPolicy`, `HPA`, `PDB`, and `/api/telemetry` server-side forwarding so the browser never needs direct cluster access to Tempo.
