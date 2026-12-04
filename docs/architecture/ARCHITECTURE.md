# FollowUpFinder — Complete System Architecture & Data Flows

> Repository: `UdaanSetu/followupfinder`  
> Cluster: `k3d` (`followupfinder`, 2 server + 2 agent nodes)  
> Container Registry: **Docker Hub (`docker.io/aditya1961/...`)**

---

## 1. High-Level Architecture Diagram

```mermaid
flowchart LR
    subgraph Clients["Clients (User Devices / Browser)"]
        WEB["Next.js 15 Web UI\nfrontend/ (:3000)"]
        MOB["Expo React Native App\nmobile/ (:8081)"]
        NTFY_APP["ntfy Mobile / Web Client\n& Email / Browser Alerts"]
    end

    subgraph K8sApp["k3d Cluster — Namespace: followupfinder"]
        ING["Traefik Ingress\nfollowupfinder.local / api. / ai."]
        FE["Pod: followupfinder-frontend\nNext.js Standalone (:3000)"]
        BE["Pod: followupfinder-backend\nFastAPI + Uvicorn (:8000)"]
        AI["Pod: followupfinder-ai\nFastAPI + Qwen3-0.6B + LoRA Round3 (CPU, :8000)"]
        SEC["K8s Runtime Secret (.env out-of-band)\n& ConfigMap (AI_SERVICE_URL)"]
    end

    subgraph External["External Cloud & Free Services"]
        ATLAS[("MongoDB Atlas\nDB: followupfinder\n5 Schema-Validated Collections")]
        GOOGLE["Google OAuth 2.0\nAccounts / OpenID"]
        NTFY["ntfy.sh Push Server\n(Optional SMTP Email)"]
    end

    subgraph K8sMon["k3d Cluster — Namespace: monitoring"]
        FB["DaemonSet: Fluent Bit\n(Inotify_Watcher false)"]
        LOKI[("Loki\nLog Store :3100")]
        PROM[("Prometheus\nMetrics DB :9090")]
        GRAF["Grafana UI (:3001)\nFollowUpFinder Dashboard & Explore"]
    end

    subgraph CICD["CI/CD & GitOps"]
        GH["GitHub\nUdaanSetu/followupfinder"]
        JENK["Jenkins (:8083)\nRun Tests -> Build -> Push"]
        DH["Docker Hub\ndocker.io/aditya1961/*"]
        ARGO["Argo CD\nGitOps Auto-Sync"]
    end

    WEB -->|HTTP + X-Correlation-ID| BE
    MOB -->|HTTP + X-Correlation-ID| BE
    ING --> FE
    ING --> BE
    ING --> AI

    BE <-->|"http://followupfinder-ai:8000\nPOST /extract, GET /health"| AI
    BE <-->|"AsyncMongoClient + certifi TLS\nCommandListener"| ATLAS
    BE <-->|"OAuth Code Exchange"| GOOGLE
    BE -->|"Due Reminders + 1-Tap Action Links"| NTFY
    NTFY --> NTFY_APP
    NTFY_APP -->|"GET /api/notifications/action?token=..."| BE
    SEC -.->|envFrom| BE

    BE & AI & FE -->|stdout JSON / CRI logs| FB
    FB --> LOKI
    PROM -->|"ServiceMonitor /metrics"| BE
    PROM -->|"cAdvisor & node-exporter"| K8sApp
    GRAF --> PROM
    GRAF --> LOKI

    GH -->|Webhook / Poll| JENK
    JENK -->|Push Images| DH
    JENK -->|Commit Helm tag| GH
    GH -->|Sync Helm Charts| ARGO
    ARGO -->|Deploy 11 K8s Resources| K8sApp
```

---

## 2. Technology Stack & Component Inventory

| Layer | Component | Path in Repo | Port (Container / Local) | Responsibility |
| --- | --- | --- | --- | --- |
| **Web Frontend** | Next.js 15 App Router + React 19 + Tailwind CSS v4 | [`frontend/`](../../frontend) | `3000` / `3000` | Auth/OAuth callback, note capture, review modal, dashboard KPIs, contacts CRUD, notification settings, audit logs viewer |
| **Mobile App** | Expo React Native + TypeScript | [`mobile/`](../../mobile) | `8081` | Mobile note capture, AI draft review, dashboard, contacts, `ntfy` setup |
| **Backend API** | FastAPI + Pydantic + PyMongo Async + PyJWT + `bcrypt` + `certifi` + `httpx` | [`backend/`](../../backend) | `8000` / `8002` | REST API, JWT & Google OAuth, date resolver, MongoDB persistence, AI orchestration, reminder scheduler, `/metrics`, JSON logging |
| **AI Service** | FastAPI + Transformers + PEFT (`Qwen3-0.6B` + `LoRA Round3`) | [`ai/`](../../ai) | `8000` / `8001` | Merged-LoRA (`merge_and_unload()`, `torch.inference_mode()`, `MAX_NEW_TOKENS=200`) JSON extraction & grounding guardrails |
| **Database** | MongoDB Atlas + Schema/Index Initializer | [`database/`](../../database) | `27017` (SRV TLS) | Idempotent `$jsonSchema` validation, indexes, and idempotent seed script for 5 collections |
| **Observability** | `kube-prometheus-stack` + `loki-stack` + `Fluent Bit` + Dashboard | [`deployment/monitoring/`](../../deployment/monitoring) | `3001` (Grafana) | Pod CPU/memory/HTTP metrics, Loki log storage, Fluent Bit polling log shipper, custom Grafana dashboard |
| **GitOps & CI/CD** | Jenkinsfiles + Helm Charts (3x 11 resources) + Argo CD | [`deployment/helm/`](../../deployment/helm), [`deployment/argocd/`](../../deployment/argocd) | `8083` (Jenkins) | Container test gates, Docker Hub builds, Helm tag bumps, Argo CD sync |
| **Cluster UI** | Headlamp (`kube-system`) & Portainer | [`headlamp-token.yaml`](../../headlamp-token.yaml) | `8084` / `8000`,`9443` | Kubernetes pod/event/log inspection & Docker management |

---

## 3. Core Runtime Flows

### 3.1 Authentication & Free Google OAuth 2.0 Flow

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend (Next.js)
    participant BE as Backend (/api/auth/*)
    participant GOOG as Google OAuth 2.0
    participant DB as MongoDB Atlas (users)

    User->>FE: Opens app / clicks Sign In
    FE->>BE: GET /api/auth/providers
    BE-->>FE: { google_oauth: true, allow_public_signup: false }

    alt Google OAuth 2.0 (100% Free)
        FE->>BE: Redirect GET /api/auth/google/login
        BE->>GOOG: Redirect with signed state + client_id
        GOOG-->>BE: GET /api/auth/google/callback?code=...&state=...
        BE->>GOOG: Exchange code for access_token & userinfo
        BE->>DB: Find or upsert user by email/google_sub
        BE-->>FE: Redirect with JWT token (?oauth_token=...)
    else Email / Password Login or Signup
        FE->>BE: POST /api/auth/login (or /register if ALLOW_PUBLIC_SIGNUP=true)
        BE->>DB: Verify bcrypt hash in users collection
        BE-->>FE: { access_token (JWT), user }
    end

    FE->>BE: GET /api/auth/me (Authorization: Bearer <JWT>)
    BE-->>FE: Authenticated user profile
```

**Security Controls**:
- Passwords hashed with `bcrypt`; never returned in responses or tests.
- Runtime secrets (`.env`: `MONGODB_URI`, `JWT_SECRET`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SMTP_*`) are excluded from Git via `.gitignore` and provisioned out-of-band into K8s Secret `followupfinder-backend-runtime-secret`.
- Helm templates store only safe placeholders (`APP_SECRET_STATUS: "configured-externally"`).

---

### 3.2 AI Note Extraction → Human Review → Save Follow-Up Flow

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend
    participant BE as Backend (/api/followups)
    participant AI as AI Pod (followupfinder-ai:8000)
    participant DB as MongoDB Atlas

    User->>FE: Pastes note ("Rahul from ABC... Call tomorrow")
    Note over FE: Generates X-Correlation-ID: ff-xxxxxxxx

    FE->>BE: POST /api/followups/extract (Header: X-Correlation-ID)
    BE->>AI: POST http://followupfinder-ai:8000/extract (X-Correlation-ID)
    AI-->>BE: Structured JSON { contact, event, followup }
    BE->>BE: Resolve relative date ("tomorrow" -> ISO datetime)
    BE->>DB: Insert extraction_logs { status: "draft", correlation_id }
    BE-->>FE: Draft JSON + extraction_log_id + X-Correlation-ID

    User->>FE: Reviews / edits fields in Review Modal & clicks Approve
    FE->>BE: POST /api/followups/approve (Header: X-Correlation-ID)
    BE->>DB: 1. Find/Insert contact in `contacts`
    BE->>DB: 2. Insert audit row in `activities` (correlation_id)
    BE->>DB: 3. Insert follow-up in `followups`
    BE->>DB: 4. Insert follow-up activity in `activities`
    BE->>DB: 5. Update `extraction_logs` (status="approved", findAndModify)
    BE-->>FE: HTTP 201 Created FollowUp + X-Correlation-ID
```

---

### 3.3 Free Notifications & 1-Tap Signed Action Flow

```mermaid
sequenceDiagram
    participant BG as Backend Scheduler Loop (15s)
    participant DB as MongoDB (followups + users)
    participant NTFY as ntfy.sh / SMTP
    actor User

    loop Every reminder_poll_interval_seconds (or 15s reconnect)
        BG->>DB: Query pending followups within remind_before_minutes
        BG->>NTFY: Publish alert with signed action URLs (Complete / Snooze 1h / Cancel)
        BG->>DB: Mark reminder_sent_at & log activity (deduplicated)
    end

    NTFY-->>User: Push notification on Phone / Desktop
    User->>NTFY: Taps "Mark Complete" or "Snooze 1h"
    NTFY->>BE: GET /api/notifications/action?token=<signed-JWT-action>
    BE->>DB: Update followup status/due_at + log activity
    BE-->>User: Confirmation HTML/JSON response
```

---

### 3.4 End-to-End Observability & `correlation_id` Tracing Flow

```mermaid
flowchart LR
    REQ["1. Frontend / Mobile\ngenerates X-Correlation-ID: ff-..."]
    MW["2. Backend Middleware\nbinds contextvars + echoes X-Correlation-ID"]
    AIC["3. Pooled AIClient (httpx)\nsends X-Correlation-ID to followupfinder-ai:8000"]
    MGO["4. MongoCorrelationListener\nlogs mongo_command + duration_ms with same ID"]
    LOG["5. Pod stdout JSON Logs\n(http_request, mongo_command, httpx)"]
    FB["6. Fluent Bit DaemonSet\n(Inotify_Watcher false, 5s poll)"]
    LOKI[("7. Loki Log Store\nns=followupfinder")]
    PROM[("Prometheus\nscrapes /metrics & cAdvisor")]
    GRAF["8. Grafana UI (:3001)\nFollowUpFinder Dashboard & Explore"]

    REQ --> MW --> AIC
    MW --> MGO
    MW & AIC & MGO --> LOG --> FB --> LOKI --> GRAF
    MW -->|"/metrics"| PROM --> GRAF
```

**Endpoints Built Into Both Python Services (`backend/` and `ai/`)**:
- `GET /livez` (`backend`): FastAPI event-loop liveness probe (`200 OK` even during transient DB reconnects).
- `GET /health`: Checks MongoDB ping + AI Pod `/health` (`200 ok` / `503 degraded`).
- `GET /info`: Build version, uptime, CPU seconds, RSS memory, open FDs, threads, feature flags.
- `GET /metrics` & `GET /prometheus`: Prometheus `0.0.4` metrics (`process_cpu_seconds_total`, `process_resident_memory_bytes`, `followupfinder_http_requests_total`, `followupfinder_http_request_duration_seconds_bucket`).

---

## 4. Database Schema Design (`followupfinder` on MongoDB Atlas)

Defined in [`database/schemas/collections.py`](../../database/schemas/collections.py) and indexed in [`database/indexes/`](../../database/indexes):

| Collection | Primary Purpose | Traceability & Key Fields |
| --- | --- | --- |
| `users` | Auth profiles & notification prefs | `email` (unique), `password_hash`, `oauth_provider`, `google_sub`, `ntfy_topic`, `remind_before_minutes` |
| `contacts` | Customer / lead directory per user | `user_id`, `name`, `organization`, `phone`, `email`, `notes` |
| `followups` | Tracked business actions & reminders | `user_id`, `contact_id`, `event` (`type`, `description`, `amount`, `status`), `followup` (`required`, `action`, `due_at`, `status`), `reminder_sent_at` |
| `activities` | Full audit trail of user & reminder actions | `user_id`, `type`, `entity_id`, **`correlation_id`**, `details`, `created_at` |
| `extraction_logs` | AI raw note → parsed JSON audit history | `user_id`, `raw_text`, `extracted_json`, `status` (`draft`/`approved`/`rejected`), **`correlation_id`** |

---

## 5. Kubernetes, Helm & CI/CD GitOps Architecture

### 5.1 CI/CD → Docker Hub → Argo CD Flow

```mermaid
flowchart LR
    DEV["Developer git push\n(feature/setup-infrastructure)"] --> J1["Jenkinsfile (AI)\nJenkinsfile.backend\nJenkinsfile.frontend\nJenkinsfile.database"]
    J1 -->|"Stage 1: Ephemeral Dockerfile.test"| TEST["pytest Unit & Integration Tests"]
    TEST -->|"Stage 2: Docker Build"| IMG["Docker Image\n:BUILD_NUMBER"]
    IMG -->|"Stage 3: dockerhub-followupfinder"| HUB["Docker Hub\ndocker.io/aditya1961/followupfinder-*"]
    HUB -->|"Stage 4: github-followupfinder"| TAG["Update image.tag in\ndeployment/helm/*/values.yaml\n[skip ci]"]
    TAG -->|"GitOps Watch"| ARGO["Argo CD Applications"]
    ARGO -->|"Helm Template & Apply"| CLUSTER["k3d Namespace: followupfinder\nRolling Update"]
```

### 5.2 Standard 11-Resource Helm Chart Layout (Per Microservice)

Each chart under [`deployment/helm/`](../../deployment/helm) (`followupfinder-ai`, `followupfinder-backend`, `followupfinder-frontend`) renders all 11 production Kubernetes manifests:

1. `ConfigMap` (`APP_BUILD_VERSION`, service URLs, CORS, env config)
2. `Role` (least-privilege namespace permissions)
3. `RoleBinding` (binds `ServiceAccount` → `Role`)
4. `Secret` (safe placeholder + `existingSecretName` reference)
5. `ServiceAccount` (`<service>-sa`)
6. `Deployment` (with `readinessProbe`, `livenessProbe`, resource requests/limits, `app.kubernetes.io/version`)
7. `PodDisruptionBudget` (`maxUnavailable: 1`)
8. `HorizontalPodAutoscaler` (`autoscaling/v2` CPU target)
9. `Ingress` (`traefik` routing for `followupfinder.local`, `api.followupfinder.local`, `ai.followupfinder.local`)
10. `Service` (`ClusterIP` with Prometheus scrape annotations)
11. `ServiceMonitor` (`monitoring.coreos.com/v1` auto-discovered by Prometheus Operator)

---

## 6. Operational Quick Reference

- **Monitoring & Dashboard manifests**: [`deployment/monitoring/`](../../deployment/monitoring)
  - [`prometheus-stack-values.yaml`](../../deployment/monitoring/prometheus-stack-values.yaml)
  - [`loki-values.yaml`](../../deployment/monitoring/loki-values.yaml)
  - [`fluent-bit-loki.yaml`](../../deployment/monitoring/fluent-bit-loki.yaml)
  - [`followupfinder-dashboard.yaml`](../../deployment/monitoring/followupfinder-dashboard.yaml) (`FollowUpFinder Production Overview`)
- **Automated Verification (`34+` checks)**:
  - Python + AI + Backend + Database + Helm (`31` tests): `pytest -v ai/tests backend/tests database/tests deployment/tests`
  - Frontend (`2` tests + `tsc`): `cd frontend && npm test && npm run typecheck`
  - Mobile (`1` test + `tsc`): `cd mobile && npm test && npm run typecheck`
