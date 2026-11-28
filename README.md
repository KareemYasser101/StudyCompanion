# StudyCompanion

AI-Powered Study Companion for Egypt University of Informatics (EUI) students (CSE 321, Fall 2026).

## Architecture

- **`apps/web`** — Next.js (App Router, TypeScript), Tailwind CSS, shadcn/ui. Proxies `/api/*` to the FastAPI backend via Next.js rewrites (same-origin cookie auth, no CORS).
- **`apps/api`** — Layered FastAPI backend (routers → services → repositories / integrations) with FastAPI background tasks for long jobs, PostgreSQL 16 + pgvector, and RustFS (S3-compatible object storage).
- **`docs/`** — SRS deliverables.

## Prerequisites

- Python 3.12 + [uv](https://docs.astral.sh/uv/)
- Node.js 20 + pnpm 9 (`corepack enable`)
- Docker + Docker Compose

## Quick Start (Local Development)

1. **Install dependencies:**
   ```bash
   pnpm install && uv sync
   ```

2. **Create `.env` from `.env.example`:**
   ```bash
   cp .env.example .env
   ```
   Generate a `JWT_SECRET` and `FERNET_KEY` and set them in `.env`:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   uv run --package api python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

3. **Start infrastructure services** (PostgreSQL + pgvector, RustFS):
   ```bash
   pnpm infra
   ```
   Default host ports (configurable via `.env`):
   - PostgreSQL: `5442` (`POSTGRES_PORT`)
   - RustFS S3 / Console: `9010` / `9011` (`RUSTFS_PORT`, `RUSTFS_CONSOLE_PORT`)

4. **Run database migrations:**
   ```bash
   pnpm migrate
   ```

5. **Run API and Web together:**
   ```bash
   pnpm dev
   ```
   - Web app: http://localhost:3000
   - API docs: http://localhost:8000/docs

## Running Full Stack in Docker

```bash
pnpm stack
```

## Useful Commands

| Command | Description |
|---|---|
| `pnpm infra` | Start Postgres and RustFS in Docker |
| `pnpm migrate` | Apply Alembic database migrations |
| `pnpm api` | Run FastAPI with hot reload on port 8000 |
| `pnpm web` | Run Next.js dev server on port 3000 |
| `pnpm dev` | Run `api` and `web` concurrently |
| `pnpm test` | Run pytest test suite against the `study_test` database |
| `pnpm types` | Generate TypeScript API types from OpenAPI schema |
| `pnpm seed` | Seed demo data (populated in Phase P6) |
| `pnpm stack` | Build and start all services via Docker Compose |
