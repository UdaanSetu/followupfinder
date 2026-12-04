# FollowUpFinder Backend — Architecture & High-Level Design

> **Service:** `followupfinder-backend` (`backend/app/main.py`)  
> **Git Branch:** `feature/backend` (and unified `master` / `develop` / `feature/setup-infrastructure`)  
> **CI/CD Pipeline:** `FollowUpFinder-Backend-CI` (`Jenkinsfile.backend`) → Docker Hub `docker.io/aditya1961/followupfinder-backend` → ArgoCD `followupfinder-backend`  
> **Runtime:** Python `3.11-slim`, FastAPI + Uvicorn (non-root UID `10001`, read-only rootfs), Port `8000` (ClusterIP) / `8002` (port-forward)

---

## 1. Layered Architecture & Request Flow

```mermaid
flowchart TB
    CLI["Web (Next.js) & Mobile (Expo APK)"] -->|"JWT / OAuth + traceparent<br/>X-Correlation-ID / X-Flow-ID / X-Flow-Step"| MW["Security & Telemetry Middleware<br/>OWASP Headers + Sliding-Window Rate Limiter + OTel Root/Server Span"]
    MW --> API["FastAPI Routers (app/api/*)<br/>users, followups, contacts, dashboard, activities, notifications, search, health"]
    API --> SVC["Service Layer (app/services/*)<br/>Auth, FollowUp + DateResolver, Contact, Dashboard, Activity, Notification, AIClient"]

    SVC -->|"POST /extract (90s timeout, X-AI-API-Key)"| AI["AI Microservice (followupfinder-ai:8000)"]
    SVC -->|"PyMongo AsyncMongoClient + certifi TLS"| REPO["Repository Layer (app/repositories/*)<br/>MongoCorrelationListener -> Child DB Spans"]
    REPO --> DB[("MongoDB Atlas — DB: followupfinder<br/>users, contacts, followups, activities, extraction_logs")]

    SVC -->|"OAuth Code Exchange"| GOOGLE["Google OAuth 2.0"]
    SVC -->|"Due Reminder Loop (60s)"| NTFY["ntfy.sh / Optional SMTP"]

    MW & REPO & SVC -->|"OTLP HTTP :4318"| TEMPO["Grafana Tempo"]
    MW & REPO -->|"JSON stdout -> Fluent Bit"| LOKI["Loki"]
    API -->|"GET /metrics"| PROM["Prometheus"]
```

---

## 2. Core Workflow (`1_login` → `4_approve_save`)

1. **`1_login` / `1_register` (`app/api/users.py`, `auth_service.py`)**:
   - Supports email/password (bcrypt + HS256 JWT) and Google OAuth 2.0 (`web` redirect `FRONTEND_URL/#oauth_token=...` or signed `platform=mobile` deep-link redirect `followupfinder://auth#oauth_token=...`).
   - `ALLOW_PUBLIC_SIGNUP` toggles email self-registration live via `/api/auth/providers`.
2. **`2_ai_extract` (`app/api/followups.py`, `followup_service.py`, `ai_client.py`)**:
   - Sends user note to `followupfinder-ai` (`90s` CPU timeout), validates structured JSON, matches existing contact in MongoDB, resolves relative date expressions (`date_resolver.py`), and records `extraction_logs` (`ai_output`) **without creating a follow-up yet**.
3. **`3_popup_validate` / `3_manual_submit`**:
   - Users review/edit AI fields in the popup or create manual follow-ups directly (`POST /api/followups`).
4. **`4_approve_save`**:
   - User-approved payload (`POST /api/followups/approve`) updates `extraction_logs.final_output`, creates/links `contacts`, persists `followups`, writes immutable `activities` audit logs, and arms reminders.

---

## 3. API Modules

| Router File | Endpoints Summary |
| --- | --- |
| `app/api/health.py` | `/health`, `/api/health`, `/livez`, `/info`, `/metrics`, `/prometheus` |
| `app/api/users.py` | `/api/auth/providers`, `/register`, `/login`, `/google/login` (`platform=web\|mobile`), `/google/callback`, `/me` |
| `app/api/followups.py` | `/api/followups/extract`, `/approve`, CRUD, `/complete`, `/cancel` |
| `app/api/contacts.py` | `/api/contacts` CRUD scoped strictly by `user_id` |
| `app/api/dashboard.py` | `/api/dashboard/summary`, `/upcoming` (`overdue`, `today`, `upcoming`) |
| `app/api/activities.py` | `/api/activities`, `/api/extraction-logs` |
| `app/api/notifications.py` | `/api/notifications/settings`, `/test`, `/action` (signed 1-tap complete/snooze) |
| `app/api/search.py` | `/api/search?q=...` across contacts and follow-ups |

---

## 4. Security & Observability Controls

* **Security Middleware (`app/core/security_middleware.py`):** Applies OWASP response headers (`CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` on `/api/auth/*`), sliding-window IP rate limits on auth and `/extract`, enforced minimum 32-byte `JWT_SECRET`, and internal `X-AI-API-Key`.
* **Pod Hardening (`deployment/helm/followupfinder-backend/`):** `runAsNonRoot: true`, `runAsUser: 10001`, `readOnlyRootFilesystem: true` (writable `/tmp` `emptyDir`), `allowPrivilegeEscalation: false`, dropped capabilities, `NetworkPolicy`, `ServiceAccount`, `HPA`, `PDB`.
* **Tracing & Redaction (`app/core/tracing.py`, `database.py`):** Disables duplicate FastAPI auto-telemetry (`telemetry={"tracing": False}`), drops `/health`/`/livez`/`/metrics` noise via `ParentBased(_NoiseFilterSampler)`, links `UI/Mobile -> Backend -> MongoDB & AI` via W3C `traceparent`, and redacts secrets (`password`, `token`, `authorization`, `cookie`, `x-ai-api-key`) to `"***"`.
