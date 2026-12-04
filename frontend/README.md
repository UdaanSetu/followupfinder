# FollowUpFinder Frontend

Next.js (App Router + TypeScript + Tailwind CSS) user interface for FollowUpFinder.

## Features
- JWT authentication (Sign In / Create Account)
- Natural-language note extraction (`POST /api/followups/extract`) with an **auto-filled Popup Review & Edit Form** before saving (`POST /api/followups/approve`)
- Manual follow-up creation & editing (`event.status` and `followup.status` managed separately)
- Dashboard summary & upcoming/overdue buckets
- Contacts directory & unified search
- Activity audit history & AI extraction evaluation logs (`ai_output` vs user-approved `final_output`)

## Setup & Run

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`.

## Architecture & Distributed Tracing

- Full component diagram, workflow telemetry (`1_login` → `4_approve_save`), and `/api/telemetry` proxy design: [`ARCHITECTURE.md`](ARCHITECTURE.md)
- CI/CD pipeline: `Jenkinsfile.frontend` (`FollowUpFinder-Frontend-CI` on branch `feature/frontend`).
