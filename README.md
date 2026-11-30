# StudyCompanion

AI-Powered Study Companion for Egypt University of Informatics (EUI) students (CSE 321, Fall 2026).

Turn lecture slides (PDF and PPTX) into cited AI answers, practice quizzes, spaced-repetition flashcards, and structured summaries.

## Project Status

### Implemented (Current Version: Phases P0–P2)

End-to-end working user flows currently available in the app:

- **Authentication & Accounts (Phase P0 — UC-01, UC-02)**
  - Register with an EUI email (`@eui.edu.eg` or any subdomain such as `@students.eui.edu.eg`, e.g. `22-101100@students.eui.edu.eg`)
  - Log in, log out, and session persistence via bcrypt password hashing and `httpOnly` JWT cookies (`/login`, `/register`, `GET /auth/me`)
- **Courses & Lecture Materials (Phase P1 — UC-06, UC-07, UC-08)**
  - Create, browse, and delete manual courses (`/courses`, `/courses/[id]`)
  - Upload PDF and PPTX lecture materials to RustFS (S3-compatible object storage) with size/type/duplicate validation
  - Background extraction per page/slide, text chunking, and pgvector embedding & indexing with live status polling, retry on failure, and material deletion
  - Inline PDF page viewer (`/api/files/{id}#page=N`) and PPTX slide viewer modal
- **AI Study Assistant (Phase P2 — UC-09, UC-10)**
  - Course-scoped and file-scoped semantic retrieval over indexed lecture chunks (`/assistant`, `POST /chat`)
  - Grounded Markdown answers with clickable `[S1]` page/slide citations
  - "Not found in your materials" safeguard when no relevant chunks meet the similarity threshold (does not count against daily quota)
  - Per-user daily AI quota tracking (`GET /chat/quota`, default `50` requests/day in `Africa/Cairo`)

### To Be Implemented (Upcoming Phases P3–P7)

The navigation includes placeholder screens for upcoming features that are not yet built:

- **Practice Quizzes (Phase P3 — UC-12, UC-15):** AI-generated MCQ and True/False quizzes, server-side grading, weak-topic detection, and retakes (`/quizzes`)
- **Flashcards & Lecture Summaries (Phase P4 — UC-13, UC-14, UC-16):** SM-2 spaced-repetition flashcards (`/flashcards`) and cached lecture summaries with Markdown export (`/summaries`)
- **Canvas LMS Integration (Phase P5 — UC-03, UC-04, UC-05):** Encrypted Canvas personal access token setup and automatic sync of courses, files, and deadlines (`/canvas`)
- **Dashboard & Account Settings (Phase P6 — UC-17, UC-18):** Overview of deadlines, due flashcards, weak topics, and quiz history (`/dashboard`), plus profile, password change, and account deletion (`/settings`)
- **Hardening & Demo Seed (Phase P7):** Demo seed script (`pnpm seed`) and final end-to-end polish

## Architecture

- **`apps/web`** — Next.js (App Router, TypeScript), Tailwind CSS, shadcn/ui. Proxies `/api/*` to FastAPI via Next.js rewrites (same-origin cookie auth, no CORS).
- **`apps/api`** — Layered FastAPI backend (routers → services → repositories / integrations) with FastAPI `BackgroundTasks` for file processing, PostgreSQL 16 + `pgvector`, and RustFS (S3-compatible object storage).
- **`docs/`** — SRS deliverables.

## Prerequisites

- Python 3.12 + [uv](https://docs.astral.sh/uv/)
- Node.js 20 + pnpm 9 (`corepack enable`)
- Docker + Docker Compose
- API keys for:
  - **Groq** (`LLM_API_KEY`) — chat completion (`LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`)
  - **Google AI Studio / Gemini** (`EMBEDDING_API_KEY`) — document & query embeddings (`EMBEDDING_PROVIDER=google_genai`, `EMBEDDING_MODEL=gemini-embedding-001`)

## Quick Start (Local Development)

1. **Install dependencies:**
   ```bash
   pnpm install && uv sync
   ```

2. **Create `.env` from `.env.example`:**
   ```bash
   cp .env.example .env
   ```
   Generate `JWT_SECRET` and `FERNET_KEY`:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   uv run --package api python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
   Set the generated secrets and your API keys in `.env`:
   - `JWT_SECRET=<generated>`
   - `FERNET_KEY=<generated>`
   - `LLM_API_KEY=<your-groq-api-key>`
   - `EMBEDDING_API_KEY=<your-google-gemini-api-key>`

   > `.env.example` already pre-fills `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`, `EMBEDDING_PROVIDER=google_genai`, `EMBEDDING_MODEL=gemini-embedding-001`, and `EMBEDDING_DIM=1536`.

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
   *(If your shell exports `NODE_ENV=production`, unset it for Next.js dev mode: `env -u NODE_ENV pnpm dev`.)*

   - Web app: http://localhost:3000
   - API docs: http://localhost:8000/docs

## Running Full Stack in Docker

After completing step 2 (`.env` configuration):

```bash
pnpm stack
```

## Feature Walkthrough

1. **Register & Log In:** Open http://localhost:3000/register and create an account using an EUI email (e.g. `22-101100@students.eui.edu.eg`).
2. **Create a Course:** Go to **Courses** (`/courses`) and add a course (e.g. `CSE 321 — Software Engineering`).
3. **Upload Lecture Materials:** Open the course, upload a `.pdf` or `.pptx` lecture file, and wait a few seconds as its status progresses through `pending` → `extracting` → `embedding` → `indexed`.
4. **Ask the AI Study Assistant:** Open **AI Assistant** (`/assistant`), select the course (and optionally a specific file), and ask a question grounded in your slides. Click `[S1]` citations to jump directly to the referenced PDF page or PPTX slide.

## Testing

Ensure infrastructure services (`pnpm infra`) are running, then run the backend test suite (runs against an isolated `study_test` database):

```bash
pnpm test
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
| `pnpm stack` | Build and start all services via Docker Compose |
