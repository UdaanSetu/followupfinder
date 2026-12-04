# FollowUpFinder Backend

Main FastAPI backend for FollowUpFinder using MongoDB (`pymongo.AsyncMongoClient`), Pydantic v2, JWT authentication, and layered architecture:

`API Router -> Service Layer -> Repository Layer -> MongoDB`

## Structure

- `app/main.py`: FastAPI application entrypoint, CORS middleware, lifespan DB connection.
- `app/core/`: Environment configuration, bcrypt + JWT security, MongoDB connection manager.
- `app/models/`: Domain constants and BSON `ObjectId` serialization helpers.
- `app/schemas/`: Pydantic v2 request/response DTOs.
- `app/repositories/`: MongoDB data access layer (`users`, `contacts`, `followups`, `activities`, `extraction_logs`).
- `app/services/`: Business logic, date expression resolution, AI service HTTP client, dashboard aggregation.
- `app/api/`: FastAPI route handlers.
- `tests/`: Automated unit and API integration tests.

## Environment Variables

Copy `backend/.env.example` to `.env` (at repo root or `backend/.env`) and configure:

- `MONGODB_URI`
- `MONGODB_DATABASE` (default: `followupfinder`)
- `AI_SERVICE_URL` (default: `http://localhost:8001`)
- `JWT_SECRET` (required for authentication)

## Run Locally

```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Swagger UI will be available at `http://localhost:8000/docs`.

## Run Tests

```bash
cd backend
pytest
```

## Architecture, Security & Observability

- Full layered architecture, workflow steps, security controls, and OpenTelemetry waterfall design: [`ARCHITECTURE.md`](ARCHITECTURE.md)
- Key security & observability env vars: `AI_INTERNAL_API_KEY`, `AI_SERVICE_TIMEOUT_SECONDS` (`90.0` default), `ALLOW_PUBLIC_SIGNUP`, `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REDIRECT_URI`, `OTEL_EXPORTER_OTLP_ENDPOINT`.
- CI/CD pipeline: `Jenkinsfile.backend` (`FollowUpFinder-Backend-CI` on branch `feature/backend`).
