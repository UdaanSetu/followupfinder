# FollowUpFinder AI Service — Architecture & High-Level Design

> **Service:** `followupfinder-ai` (`ai/service.py`)  
> **Git Branch:** `feature/ai` (and unified `master` / `develop` / `feature/setup-infrastructure`)  
> **CI/CD Pipeline:** `FollowUpFinder-AI-CI` (`Jenkinsfile`) → Docker Hub `docker.io/aditya1961/followupfinder-ai` → ArgoCD `followupfinder-ai`  
> **Runtime:** Python `3.11-slim` (non-root UID `10001`), CPU inference (`Qwen3-0.6B` + `LoRA Round3`), Port `8000`

---

## 1. Architectural Boundary & Responsibilities

The AI microservice is strictly a stateless NLP structured-extraction engine. It has **no direct database access** and performs **no calendar math or business-rule side effects**:

```mermaid
flowchart LR
    BE["FollowUpFinder Backend<br/>followupfinder-backend:8000"] -->|"POST /extract<br/>X-AI-API-Key + traceparent<br/>X-Correlation-ID / X-Flow-ID"| API["FastAPI App (ai/service.py)<br/>telemetry: tracing=False"]
    API -->|"load_model() singleton"| MOD["Qwen3-0.6B + LoRA Round3<br/>(read-only /models/*, CPU)"]
    MOD -->|"raw JSON text"| PARSE["parser.py + grounding.py<br/>Strip ungrounded fields"]
    PARSE -->|"JSON contact/event/followup"| BE

    API -->|"OTLP HTTP :4318/v1/traces"| TEMPO["Grafana Tempo (monitoring)"]
    API -->|"stdout structured JSON logs"| FB["Fluent Bit -> Loki"]
    PROM["Prometheus ServiceMonitor"] -->|"GET /metrics"| API
```

---

## 2. Internal Module Layout

| Path | Responsibility |
| --- | --- |
| `ai/service.py` | FastAPI HTTP wrapper (`lifespan`, `/extract`, `async /health`, `async /info`, `/metrics`, `X-AI-API-Key` validation, OTel span & JSON logging) |
| `ai/inference/model_loader.py` | Cached singleton loader for `Qwen3-0.6B` base model + `LoRA Round3` adapter on CPU |
| `ai/inference/prompt.py` | User-only Qwen prompt contract aligned with LoRA Round3 training format |
| `ai/inference/inference.py` | `extract_followup(text)` orchestration (tokenize → deterministic generation → parse → ground) |
| `ai/inference/parser.py` | JSON extraction & schema validation (`InferenceParseError` on malformed output) |
| `ai/inference/grounding.py` | Anti-hallucination filter ensuring extracted entities/descriptions are grounded in input text |
| `ai/tests/` | Automated unit & FastAPI integration tests (`test_grounding.py`, `test_service.py`) |
| `deployment/helm/followupfinder-ai/` | Helm chart (Deployment with `Recreate` strategy & `4608Mi` RAM limit, ClusterIP Service, NetworkPolicy, HPA, PDB, ServiceMonitor) |

---

## 3. HTTP Endpoints

| Method & Path | Auth | Purpose |
| --- | --- | --- |
| `POST /extract` | `X-AI-API-Key` (when `AI_INTERNAL_API_KEY` is set) | Extract `contact`, `event`, and `followup` draft JSON from raw business note text (`18–25 s` typical on CPU) |
| `GET /health` | Public (`async`) | Non-blocking readiness/liveness probe (`503` while model loads, `200` once `model_loaded: true`) |
| `GET /info` | Public (`async`) | Model metadata (`Qwen3-0.6B`, `LoRA Round3`), load state, device, and process CPU/RSS telemetry |
| `GET /metrics`, `/prometheus` | Prometheus scrape | `followupfinder_ai_model_loaded`, `followupfinder_ai_extract_requests_total`, `followupfinder_ai_extract_errors_total`, `followupfinder_ai_extract_duration_seconds_sum`, process CPU & RSS |

---

## 4. Security, Resource & Observability Design

* **Internal API Key:** Rejects unauthenticated `/extract` calls with `401` using constant-time `hmac.compare_digest` against `AI_INTERNAL_API_KEY`.
* **Container Hardening:** Runs as unprivileged user `10001` (`allowPrivilegeEscalation: false`, dropped capabilities, `RuntimeDefault` seccomp, `automountServiceAccountToken: false`). Base model & LoRA weights mount `readOnly: true` from hostPath `/models/Qwen3-0.6B` and `/models/lora-round3`.
* **Memory & Rollout Strategy:** `Qwen3-0.6B` + `LoRA Round3` holds ~`2714 MiB` steady-state RSS on CPU and spikes during weight load; Helm configures `requests.memory: 1536Mi`, `limits.memory: 4608Mi`, `limits.cpu: "2"`, and `strategy.type: Recreate` to prevent double-allocation OOMKills during updates.
* **Distributed Tracing & Logs:** Extracts W3C `traceparent` from Backend, emits `AI POST /extract` server spans to Tempo with redacted headers (`x-ai-api-key: ***`), `ai.model`, `ai.adapter`, `duration_ms`, `flow.id`, `flow.step`, `correlation.id`, and prints structured JSON stdout logs collected by Fluent Bit → Loki.
