# StudyCompanion

AI-Powered Study Companion for Egypt University of Informatics (EUI) students (CSE 321 Software Engineering, Fall 2026).

StudyCompanion takes lecture slides (PDF and PPTX), either uploaded by the student or imported from Canvas LMS. From them it produces AI answers that cite the source slides, practice quizzes, spaced-repetition flashcards and lecture summaries. A dashboard shows what to study next.

## Project Status

All planned phases (P0–P7) are implemented. The backend test suite has **73 tests** and all of them pass (`pnpm test`).

| Phase | Feature | Use cases | Screens / endpoints |
|---|---|---|---|
| P0 | Register, log in, log out (EUI email only, bcrypt, httpOnly JWT cookie) | UC-01, UC-02 | `/register`, `/login`, `/auth/*` |
| P1 | Courses and lecture materials: upload PDF/PPTX, extract text, chunk, embed and index with pgvector | UC-06, UC-07, UC-08 | `/courses`, `/materials`, `/files` |
| P2 | AI study assistant: grounded answers with `[S1]` page/slide citations, "not found in your materials" safeguard, daily AI quota | UC-09, UC-10 | `/assistant`, `/chat` |
| P3 | Practice quizzes: MCQ and True/False generation, server-side grading, weak-topic detection, retakes | UC-12, UC-15 | `/quizzes`, `/attempts` |
| P4 | SM-2 flashcards and cached lecture summaries with Markdown export | UC-13, UC-14, UC-16 | `/flashcards`, `/summaries` |
| P5 | Canvas LMS: encrypted personal access token, import of courses, files and deadlines | UC-03, UC-04 | `/canvas` |
| P6 | Dashboard (due cards, average score, next deadline, indexed files, weak topics, recent quizzes) and account settings (profile, password change, Canvas disconnect, account deletion) | UC-05, UC-17, UC-18 | `/dashboard`, `/settings`, `/account` |
| P7 | Demo seed script and final polish | — | `pnpm seed` |

## Architecture

- **`apps/web`**: Next.js (App Router, TypeScript), Tailwind CSS and shadcn/ui. Next.js rewrites proxy `/api/*` to FastAPI, so cookie auth stays same-origin and no CORS setup is needed.
- **`apps/api`**: layered FastAPI backend (routers → services → repositories / integrations).
  - PostgreSQL 16 with `pgvector`, accessed through SQLAlchemy async with Alembic migrations.
  - RustFS, an S3-compatible object store, holds the lecture files.
  - FastAPI `BackgroundTasks` handle file processing.
  - Groq is the LLM and Gemini provides the embeddings.
- **`docs/`**: SRS deliverables and diagrams.

## Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 20 and pnpm 9 (`corepack enable`)
- Docker and Docker Compose
- API keys (only needed for the real AI features; see "Running without API keys" below):
  - **Groq** (`LLM_API_KEY`) for chat, quizzes, flashcards and summaries
  - **Google AI Studio / Gemini** (`EMBEDDING_API_KEY`) for document and query embeddings

## Setup and Run (from a clean clone)

1. **Install dependencies**
   ```bash
   pnpm install
   uv sync
   ```

2. **Create `.env`**
   ```bash
   cp .env.example .env
   ```
   Generate the two secrets:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"                                   # JWT_SECRET
   uv run --package api python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # FERNET_KEY
   ```
   Then fill in `.env`:

   | Key | Value |
   |---|---|
   | `JWT_SECRET` | generated above |
   | `FERNET_KEY` | generated above (encrypts Canvas tokens) |
   | `LLM_API_KEY` | your Groq key |
   | `EMBEDDING_API_KEY` | your Gemini key |

   The rest of `.env.example` already holds working local defaults: database URL, RustFS credentials, ports, `LLM_MODEL=openai/gpt-oss-120b`, `EMBEDDING_MODEL=gemini-embedding-001`, `EMBEDDING_DIM=1536`, `AI_DAILY_QUOTA=50` and `AI_QUOTA_TIMEZONE=Africa/Cairo`.

3. **Start the database and object storage**
   ```bash
   pnpm infra
   ```
   This starts PostgreSQL + pgvector on port `5442` and RustFS on `9010` (S3) and `9011` (console). The ports can be changed in `.env`.

4. **Create the database schema**
   ```bash
   pnpm migrate
   ```

5. **Load the demo data (sample data)**
   ```bash
   pnpm seed
   ```
   This creates a ready-to-use demo account:

   - **Email:** `demo@students.eui.edu.eg`
   - **Password:** `StudyPass123!`
   - **Data:**
     - two courses (Software Engineering, Operating Systems) with indexed lecture files
     - four upcoming deadlines
     - a finished demo quiz with two attempts and weak topics
     - four flashcards, three of them due today
     - a connected Canvas status

   The script is idempotent, so running it again does not duplicate data. Indexing the lecture files calls the embedding provider configured in `.env`.

6. **Run the API and the web app**
   ```bash
   pnpm dev
   ```
   - Web app: http://localhost:3000
   - API docs (Swagger): http://localhost:8000/docs

   If your shell exports `NODE_ENV=production`, run `env -u NODE_ENV pnpm dev`.

### Running without API keys

Set `LLM_PROVIDER=fake` and `EMBEDDING_PROVIDER=fake` in `.env`. The app then uses deterministic local responses and embeddings. Every screen works, but the AI output is placeholder text. The test suite always uses the fake providers.

### Full stack in Docker

After step 2:
```bash
pnpm stack
```

## Feature Walkthrough

Log in as the demo user, or register with any EUI email such as `22-101100@students.eui.edu.eg`.

1. **Dashboard** (`/dashboard`): the summary cards, flashcards due today, the next 14 days of deadlines, weak topics with a "Practise" shortcut, and recent quiz scores.
2. **Courses** (`/courses`): create a course and upload a `.pdf` or `.pptx`. Its status moves through `pending → extracting → embedding → indexed`.
3. **AI Assistant** (`/assistant`): ask a question about a course or a single file. Click an `[S1]` citation to open the exact page or slide.
4. **Quizzes** (`/quizzes`): generate a quiz from indexed material, answer it, and see the score, explanations and weak topics.
5. **Flashcards** (`/flashcards`): generate cards and review them with Again / Hard / Good / Easy (SM-2 scheduling).
6. **Summaries** (`/summaries`): generate a lecture summary and export it as Markdown.
7. **Canvas** (`/canvas`): connect a Canvas personal access token and import courses, files and deadlines.
8. **Settings** (`/settings`): change your name or password, disconnect Canvas, log out, or delete the account. Deleting the account asks for your password and removes all rows and stored files.

## Testing

The tests run against a separate `study_test` database and a `materials-test` bucket, so development data is never touched. Infrastructure must be running:

```bash
pnpm infra
pnpm test                                        # 73 tests
uv run pytest apps/api/tests -v                  # verbose, one line per test case
uv run pytest apps/api/tests/test_dashboard_and_account_api.py   # a single module
```

## Useful Commands

| Command | Description |
|---|---|
| `pnpm infra` | Start Postgres and RustFS in Docker |
| `pnpm migrate` | Apply Alembic migrations |
| `pnpm seed` | Create the demo account and sample data |
| `pnpm api` | Run FastAPI with hot reload on port 8000 |
| `pnpm web` | Run the Next.js dev server on port 3000 |
| `pnpm dev` | Run `api` and `web` together |
| `pnpm test` | Run the pytest suite against `study_test` |
| `pnpm types` | Generate TypeScript API types from the OpenAPI schema (API must be running) |
| `pnpm stack` | Build and start every service with Docker Compose |

## Troubleshooting

- **`connection refused` on port 5442 or 9010**: the infrastructure is not running. Run `pnpm infra` and check it with `docker compose ps`.
- **A file stays in `failed`**: check that `EMBEDDING_API_KEY` is set, then press **Retry** on the material.
- **"Daily limit reached, resets at midnight."**: the AI quota (`AI_DAILY_QUOTA`) resets at midnight Africa/Cairo time.
- **Port already in use**: change `POSTGRES_PORT`, `RUSTFS_PORT` or `RUSTFS_CONSOLE_PORT` in `.env` and update `DATABASE_URL` / `S3_ENDPOINT` to match.
