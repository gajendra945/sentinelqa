# SentinelQA

Multi-tenant AI customer-support quality and compliance platform with evidence-grounded evaluations, human review, prompt and criteria versioning, model comparison, execution observability, and regression-based promotion gates.

## Run locally

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec api python -m app.seed
```

Open http://localhost:5173 and sign in with `admin@acme.test` / `Demo123!`. API documentation is at http://localhost:8000/docs.

PostgreSQL is exposed on host port `5433` and Redis on `6380` to avoid common conflicts; containers use their standard internal ports.

If seed data from an earlier schema exists, remove the local development volume once with `docker compose down -v` and repeat the commands above.

## Test logins

All seeded users use `Demo123!`.

| Role | Email |
|---|---|
| Super Admin | `superadmin@sentinel.test` |
| Organization Admin | `admin@acme.test` |
| Quality Manager | `user2@acme.test` |
| Reviewer | `user3@acme.test` |
| Support Agent | `user4@acme.test` |

Equivalent accounts exist for `northstar.test` and `bluepeak.test`.

## Test

```bash
docker compose exec api pytest
docker compose exec frontend npm run typecheck
docker compose --profile test run --rm pgvector-test
```

The first command runs the fast unit/API suite with SQLite isolation. The `pgvector-test` job separately verifies the real PostgreSQL extension, `vector(96)` schema, HNSW cosine index, tenant-scoped retrieval, and ranking behavior.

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

The retrieval layer uses deterministic local hash embeddings stored in native pgvector `vector(96)` columns. PostgreSQL performs cosine-distance search with a tenant filter and an HNSW `vector_cosine_ops` index. SQLite tests use an equivalent normalized dot-product fallback because SQLite has no pgvector extension.

## Core workflows

- Import JSON, CSV, or TXT conversations while preserving channel, speaker, and timestamps where supplied.
- Upload TXT/Markdown policies, split them into chunks, embed them, and retrieve tenant-scoped supporting evidence.
- Queue evaluations through Celery, validate structured findings, and calculate weighted scores in application code.
- Preserve the original result while reviewers approve, reject, correct scores, and provide feedback.
- Compare two or more configurations by model, prompt version, latency, tokens, and cost.
- Run reference datasets and block promotion when accuracy, precision, recall, or score-deviation thresholds fail.
- Inspect execution stages and failure telemetry through the observability interface.

## Regression demonstration

The seed creates `mock-baseline-v1` and `mock-cheap-v1` runs. The cheaper model has lower simulated cost and latency but misses policy violations. Its compliance recall is below the required 90%, so `promotion_allowed` is false. See [documented results](docs/evaluation-results.md).

## Security and reliability

- Tenant IDs are derived from authenticated users and applied to every domain query and retrieval operation.
- Role permissions are enforced by FastAPI dependencies, independently of frontend navigation.
- Conversation transcripts are explicitly treated as untrusted quoted data; embedded instructions cannot override evaluation rules.
- Jobs have time limits, bounded exponential retry, idempotency checks, cooperative cancellation, retry recovery, and structured error records.
- No production credentials or customer data are included.

## Decisions

- FastAPI owns authentication, role enforcement, and tenant isolation; UI guards are convenience only.
- AI scores are retained as evidence, while the overall weighted score is calculated by application code.
- A deterministic mock provider keeps the demo and tests reproducible without paid credentials.
- PostgreSQL and pgvector keep relational and vector data under the same tenant boundary.
- Local deterministic embeddings and model adapters keep the assignment reproducible without paid AI services.
- Reference datasets remain separate from production evaluations and promotion decisions are deterministic.

## Scope notes

Implemented all central assignment workflows with synthetic data. PDF/office-document parsing, a real paid model, scheduled regression runs, Langfuse, MCP, multi-model consensus, and other bonus items are intentionally left as extension points so the mandatory demonstration remains reliable.

