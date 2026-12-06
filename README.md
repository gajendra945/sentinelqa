# SentinelQA

Multi-tenant AI customer-support quality and compliance platform. The first implementation milestone includes a Docker development environment, organization-scoped authentication, five roles, conversation APIs, dashboard metrics, deterministic scoring, and seeded demo accounts.

## Run locally

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec api python -m app.seed
```

Open http://localhost:5173 and sign in with `admin@acme.test` / `Demo123!`. API documentation is at http://localhost:8000/docs.

## Test

```bash
docker compose exec api pytest
docker compose exec frontend npm test -- --run
```

## Architecture

```mermaid
flowchart LR
  UI[React + TypeScript] --> API[FastAPI / RBAC]
  API --> DB[(PostgreSQL + pgvector)]
  API --> Q[Redis queue]
  Q --> W[Celery worker]
  W --> R[Evidence retrieval]
  R --> AI[Mock or real model adapter]
  AI --> V[Schema validation + deterministic scoring]
  V --> DB
```

## Decisions

- FastAPI owns authentication, role enforcement, and tenant isolation; UI guards are convenience only.
- AI scores are retained as evidence, while the overall weighted score is calculated by application code.
- A deterministic mock provider keeps the demo and tests reproducible without paid credentials.
- PostgreSQL and pgvector keep relational and vector data under the same tenant boundary.

