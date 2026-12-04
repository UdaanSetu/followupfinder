# FollowUpFinder

**Repository:** `UdaanSetu/followupfinder`

FollowUpFinder is a microservice + GitOps application that extracts contacts, business events, and follow-up reminders from unstructured notes using a fine-tuned local Qwen3-0.6B + LoRA model, stores reviewed entries in MongoDB, triggers on-device/push reminders, and ships with full Kubernetes, Jenkins CI/CD, ArgoCD GitOps, and Prometheus/Loki/Tempo observability.

## Repository Layout

| Directory / File | Purpose | Dedicated Branch & Pipeline |
| --- | --- | --- |
| `ai/`, `Jenkinsfile`, `deployment/helm/followupfinder-ai/` | CPU-first FastAPI inference service (`Qwen3-0.6B` + `LoRA Round3`) | `feature/ai` (`FollowUpFinder-AI-CI`) |
| `backend/`, `database/`, `Jenkinsfile.backend`, `deployment/helm/followupfinder-backend/` | FastAPI REST API, MongoDB repositories/schemas, Google OAuth, notifications | `feature/backend` (`FollowUpFinder-Backend-CI`) |
| `frontend/`, `Jenkinsfile.frontend`, `deployment/helm/followupfinder-frontend/` | Next.js 15 web application and OpenTelemetry browser tracing | `feature/frontend` (`FollowUpFinder-Frontend-CI`) |
| `mobile/` | React Native / Expo Android app (`com.udaansetu.followupfinder`) | Managed on unified branch |
| `deployment/`, `Jenkinsfile.database` | Helm charts, ArgoCD `Application` manifests, Prometheus/Loki/Tempo configs | `feature/setup-infrastructure` |
| `docs/` | Architecture documentation (`ARCHITECTURE.md`) and design records | `feature/setup-infrastructure` |

## Branch & GitOps Workflow

- Each microservice has its own isolated branch (`feature/ai`, `feature/backend`, `feature/frontend`) monitored by its corresponding Jenkins Multibranch Pipeline (`FollowUpFinder-AI-CI`, `FollowUpFinder-Backend-CI`, `FollowUpFinder-Frontend-CI`) and deployed continuously by ArgoCD (`followupfinder-ai`, `followupfinder-backend`, `followupfinder-frontend`).
- `feature/setup-infrastructure` contains the complete unified codebase, mobile app, monitoring stack, and documentation.
