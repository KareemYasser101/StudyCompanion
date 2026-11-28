# StudyCompanion — Implementation Plan

> AI-Powered Study Companion for EUI Students · CSE 321, Fall 2026
> Team: Kareem Yasser (22-101124) · Fares Abdelwahid (22-101100)
> Requirements source of truth: `EUI_Study_Companion_Deliverable3_SRS.docx`. It defines FR-01…FR-26, NFR-01…NFR-21 and UC-01…UC-18. Every phase below names the IDs it implements.

**Scope note.** The system runs **locally** with Docker Compose so it can be shown to the course instructor; it is not deployed to production. The scope is deliberately small: **turn a student's lecture slides into cited answers, quizzes, flashcards and summaries**, with Canvas as the source of courses, files and deadlines. Every decision below picks the simplest option that still meets the SRS and normal good practice.

---

## 1. Architecture

**Style: a client–server system with a layered backend (a modular monolith). Long jobs run as FastAPI background tasks inside the API process.**

- **Layered backend.** The API is split into layers that each call only the layer below. This is the simplest structure that keeps a two-person codebase organised.
- **Background jobs reuse the service layer.** The long jobs (Canvas import, file processing) run with FastAPI's built-in `BackgroundTasks` after the response is sent, and they call the same service layer. No extra worker process or message broker is needed.
- **Feature folders inside each layer.** Each layer is split into files by feature (auth, canvas, courses, materials, chat, quizzes, flashcards, summaries, dashboard), which keeps files small without adding layers.

```
┌────────────────────────────────────────────────────────────────────────┐
│ PRESENTATION      apps/web — Next.js + Tailwind (browser)              │
└───────────────────────────────┬────────────────────────────────────────┘
                                │ REST/JSON · multipart · JWT in httpOnly cookie
┌───────────────────────────────▼────────────────────────────────────────┐
│ apps/api                                                               │
│  API LAYER        routers · Pydantic schemas · auth/quota dependencies │
│  SERVICE LAYER    business logic per feature  ◄── also called by jobs  │
│  DATA ACCESS      repositories (SQLAlchemy)  │ INTEGRATIONS            │
│                                              │ canvas_client · llm ·   │
│                                              │ parsers · storage (S3)  │
│  BACKGROUND JOBS  jobs/ — run by FastAPI BackgroundTasks (same process)│
└────┬──────────────────────────┬──────────┬─────────┬──────────┬────────┘
     ▼                          ▼          ▼         ▼          ▼
PostgreSQL + pgvector       RustFS (S3)  Canvas   LLM API
```

**Layer rules (these are what make it layered):**
1. A layer calls only the layer directly below it. Routers never import ORM models or repositories.
2. Routers check input, call one service function and return a Pydantic schema. They contain no logic.
3. Services hold all business logic. Only services call repositories and integrations.
4. Only `integrations/` talks to anything outside the process (Canvas, LLM, RustFS). Tests mock that one place.
5. Background jobs stay thin: open their own DB session and call one service function.

---

## 2. Technology decisions

| Concern | Choice | Notes |
|---|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn | SRS §1.3 |
| ORM / DB driver | SQLAlchemy 2 (async) + asyncpg; Alembic migrations | SRS §3.2.4 |
| Database | PostgreSQL 16 + pgvector (`pgvector/pgvector:pg16`) | HNSW index, cosine distance |
| Background jobs | **FastAPI `BackgroundTasks`** (built in) | Job progress lives in DB `status` columns; unfinished jobs are re-run on startup. No Celery, no RabbitMQ, nothing scheduled. |
| Object storage | **RustFS** (S3-compatible) via `boto3` | Bucket `materials`; key `{user_id}/{material_id}/{filename}`; path-style addressing; bucket created on startup. Pin the image tag. MinIO is a `.env` swap. |
| AI | LangChain chat model + embeddings; provider and model set in `.env` | Structured output (Pydantic) for quizzes, flashcards and summaries. **No streaming.** |
| Parsing | PyMuPDF (PDF, per page), python-pptx (per slide) | **PDF and PPTX only**; each chunk keeps `page_or_slide` |
| Chunking | `RecursiveCharacterTextSplitter`, ~800 tokens, 100 overlap, within each page/slide | |
| Auth | bcrypt (`pwdlib`, cost ≥ 12), JWT (`pyjwt`) in httpOnly SameSite=Lax cookie, 24 h | FR-02, FR-03, NFR-12, NFR-14 |
| Canvas token encryption | `cryptography.Fernet`; key in `.env` | NFR-12 |
| Canvas HTTP | `httpx` + `Link`-header pagination; retries with exponential back-off in the job (`tenacity`) | FR-07 |
| Spaced repetition | SM-2, written by hand (Again/Hard/Good/Easy) | FR-23 |
| Frontend | Next.js (App Router, TypeScript) + Tailwind + shadcn/ui | |
| Frontend → API | Next.js `rewrites`: `/api/*` → FastAPI | Same origin, so no CORS |
| API types | `openapi-typescript` generates `apps/web/lib/api-types.ts` | `pnpm types` |
| Package manager + command runner | **pnpm** (workspace containing `apps/web`); root scripts run every app | §3.2 |
| Python monorepo | **uv workspace** (one `uv.lock`) | |
| Tests | pytest, `respx` (HTTP mocks), LangChain `FakeListChatModel` and fake embeddings | |

**Deliberately left out** (not in the SRS any more): forgot password, conversation history, streaming answers, short-answer questions, deck management, recommendations, progress charts, revision calendar, notifications/email, scheduled Canvas sync, announcements, admin UI, Nginx/TLS, Redis, Make.

---

## 3. Monorepo layout

```
study_companion/
├── apps/
│   ├── web/                         # Next.js frontend
│   │   ├── app/(auth)/{login,register}/
│   │   ├── app/(app)/               # layout.tsx = sidebar shell (SRS §3.1)
│   │   │   ├── dashboard/  courses/  courses/[id]/  courses/[id]/upload/
│   │   │   ├── assistant/  quizzes/  quizzes/[id]/  flashcards/  summaries/
│   │   │   └── settings/  canvas/
│   │   ├── components/              # ui/ (shadcn) + feature components
│   │   ├── lib/api.ts               # fetch wrapper, credentials:'include', 401 → /login
│   │   ├── lib/api-types.ts         # generated
│   │   ├── next.config.ts           # rewrites /api/:path* → API_URL/:path*
│   │   ├── package.json             # "name": "web"
│   │   └── Dockerfile
│   └── api/                         # FastAPI backend (background jobs run in-process)
│       ├── src/api/
│       │   ├── main.py              # app factory, routers, lifespan (ensure bucket)
│       │   ├── core/                # config.py, db.py, security.py, deps.py (current_user, ai_quota)
│       │   ├── routers/             # auth canvas courses materials files chat quizzes
│       │   │                        # flashcards summaries dashboard settings
│       │   ├── schemas/  services/  repositories/  models/
│       │   ├── integrations/        # canvas_client.py llm.py parsers.py storage.py
│       │   ├── jobs/                # materials.py, canvas.py, recovery.py (BackgroundTasks jobs)
│       │   └── scripts/seed.py
│       ├── alembic/  alembic.ini    # script_location = %(here)s/alembic
│       ├── tests/
│       ├── pyproject.toml
│       └── Dockerfile
├── docs/                            # SRS deliverables
├── docker-compose.yml
├── pyproject.toml                   # [tool.uv.workspace] members = ["apps/api"]
├── uv.lock
├── package.json                     # pnpm scripts = command runner (§3.2)
├── pnpm-workspace.yaml              # packages: ["apps/web"]
├── pnpm-lock.yaml
├── .env.example
├── IMPLEMENTATION_PLAN.md
└── README.md
```

### 3.1 Docker Compose services

| Service | Image / build | Ports (host) |
|---|---|---|
| postgres | `pgvector/pgvector:pg16` | `${POSTGRES_PORT:-5442}` |
| rustfs | `rustfs/rustfs:1.0.7` with `RUSTFS_ACCESS_KEY` / `RUSTFS_SECRET_KEY` set | `${RUSTFS_PORT:-9010}` (S3), `${RUSTFS_CONSOLE_PORT:-9011}` (console) |
| api | `apps/api/Dockerfile` → `uvicorn api.main:app` | 8000 |
| web | `apps/web/Dockerfile` | 3000 |

Dockerfiles use the repo root as build context, because the lockfiles live at the root.

### 3.2 pnpm scripts (root `package.json`)

```json
{
  "name": "study-companion",
  "private": true,
  "packageManager": "pnpm@<pinned version>",
  "scripts": {
    "infra":   "docker compose up -d postgres rustfs",
    "api":     "uv run --package api uvicorn api.main:app --reload --port 8000",
    "web":     "pnpm --filter web dev",
    "dev":     "concurrently -n api,web -c auto \"pnpm api\" \"pnpm web\"",
    "migrate": "uv run --package api alembic -c apps/api/alembic.ini upgrade head",
    "types":   "pnpm --filter web exec openapi-typescript http://localhost:8000/openapi.json -o lib/api-types.ts",
    "test":    "uv run pytest apps/api/tests",
    "seed":    "uv run --package api python -m api.scripts.seed",
    "stack":   "docker compose up --build"
  },
  "devDependencies": { "concurrently": "<pinned version>" }
}
```

- **First run:** `corepack enable && pnpm install && uv sync`.
- **Development:** `pnpm infra && pnpm migrate && pnpm dev`.
- **Demo:** `pnpm stack`.
- **Script names:** the full-stack script is `stack`, not `up`, because `pnpm up` is pnpm's built-in alias for `pnpm update`.

### 3.3 `.env.example`

```
POSTGRES_PORT=5442               # host ports chosen to avoid clashes with other local projects
RUSTFS_PORT=9010
RUSTFS_CONSOLE_PORT=9011
DATABASE_URL=postgresql+asyncpg://study:study@localhost:5442/study
S3_ENDPOINT=http://localhost:9010
S3_ACCESS_KEY=change-me
S3_SECRET_KEY=change-me
S3_BUCKET=materials
JWT_SECRET=change-me
FERNET_KEY=                       # python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"
EUI_EMAIL_DOMAIN=eui.edu.eg
CANVAS_BASE_URL=https://<EUI-canvas-domain>
LLM_PROVIDER=
LLM_MODEL=
EMBEDDING_PROVIDER=
EMBEDDING_MODEL=
EMBEDDING_DIM=1536                # must match the embedding model; used by the migration
LLM_API_KEY=
AI_DAILY_QUOTA=50
```

---

## 4. System design

### 4.1 Data model (13 tables)

```
users(id, full_name, email UQ, password_hash, created_at)
canvas_connections(user_id PK, token_encrypted, canvas_user_id, canvas_name, token_status[valid|invalid],
                   import_status[idle|running|complete|partial|failed], last_import_at?)
courses(id, user_id, source[canvas|manual], canvas_id?, name, code?)            UQ(user_id, canvas_id)
materials(id, user_id, course_id, source[canvas|upload], canvas_file_id?, canvas_updated_at?,
          filename, mime, object_key, size_bytes, sha256,
          status[pending|extracting|embedding|indexed|failed], error?, created_at)  UQ(course_id, sha256)
chunks(id, material_id, user_id, course_id, page_or_slide, content, embedding vector(EMBEDDING_DIM))
       -- HNSW (vector_cosine_ops); btree (user_id, course_id)
deadlines(id, course_id, canvas_id, kind[assignment|quiz], title, due_at?)       UQ(course_id, kind, canvas_id)
quizzes(id, user_id, course_id, title, difficulty, material_ids jsonb, created_at)
quiz_questions(id, quiz_id, position, type[mcq|tf], question, options jsonb, answer, explanation, topic, source jsonb)
quiz_attempts(id, quiz_id, user_id, question_order jsonb, score?, weak_topics jsonb?, started_at, finished_at?)
attempt_answers(attempt_id, question_id, answer, is_correct)                     PK(attempt_id, question_id)
flashcards(id, user_id, course_id, front, back, topic, source jsonb, ease=2.5, interval_days=0,
           repetitions=0, due_at)                                              -- deck = course (FR-21)
summaries(id, user_id, material_id UQ, content jsonb, created_at)
ai_usage(user_id, day, count)                                                    PK(user_id, day)
```

- **Ownership (NFR-13):** every row belongs to a user, directly or through `course_id`. Every repository function takes `user_id`, and a row that is missing or not owned returns **404**.
- **Account deletion (FR-05):** all foreign keys use `ON DELETE CASCADE`, so deleting an account is one `DELETE FROM users` plus deleting the RustFS prefix `{user_id}/`.

### 4.2 Background jobs (FastAPI `BackgroundTasks`)

- **How:** a router calls `background_tasks.add_task(job, id)`; the job runs in the API process after the response is sent. It opens its own session with `async_session_factory` (the request session is already closed) and calls the service layer. CPU-heavy parsing runs in a thread with `run_in_threadpool` so the event loop stays responsive.
- **Recovery (NFR-11):** in-process jobs are lost if the API stops, so on startup `recover_unfinished_jobs()` re-runs materials left in a non-final status and marks imports left `running` as `failed` so the student can start them again.

| Job | Started by | Does |
|---|---|---|
| `process_material(material_id)` | upload (P1), Canvas import (P5), "Retry", startup recovery | RustFS → extract per page/slide → chunk → embed (batched) → chunks → `indexed`. No text → `failed – no text found`. Provider errors: 3 retries, then `failed`. (FR-14, UC-07) |
| `import_canvas(user_id)` | connect, "Import Now", "Import from Canvas" | FR-07/FR-08 flow in §4.3. 401 → `token_status=invalid`, no retry. Rate limit → back-off, max 5 retries, then `partial`. New files are processed one after another inside the same job. |

### 4.3 Key flows (these match the sequence diagrams in SRS §5.3)

- **Upload (UC-08):** `POST /materials` (multipart) checks the type by content (PDF/PPTX), size (≤ 50 MB), count (≤ 10) and sha256 duplicate. It then puts the file in RustFS, inserts a `pending` material and schedules the `process_material` background job. The UI polls `GET /materials?course_id=` every 2 s while any file is not final.
- **Ask (UC-09/UC-10, SD-2):**
  1. Check the quota (429 if used up) and the question length (1–2,000 characters).
  2. Embed the question.
  3. Search with `ORDER BY embedding <=> :q LIMIT 6`, filtered by `user_id` and `course_id` (plus `material_id` when a file is selected), and drop chunks below the similarity threshold.
  4. If no chunk is left, return `{found:false}`. The LLM is not called and the request is not counted.
  5. Otherwise send one prompt with the sources labelled `[S1] Lecture3.pdf · p.4`, increment `ai_usage`, and return `{answer, sources:[{label, material_id, filename, page_or_slide}]}`.
- **Generation (UC-11):** one shared helper, `generate_structured(user_id, chunks, schema, prompt)`, handles the quota check, `llm.with_structured_output(Schema)`, validation, one retry of invalid items, and counting. The quiz, flashcard and summary services all use it.
- **Quiz (UC-12/UC-15, SD-3):**
  - `POST /quizzes/generate` builds the quiz from chunks spread over the selected materials. It returns `{quiz_id, attempt_id, questions}` **without the answers**.
  - `POST /attempts/{id}/answers` grades the answer on the server and returns `{is_correct, explanation, source}`.
  - `POST /attempts/{id}/finish` stores the score and the weak topics (topics under 60% correct).
  - `POST /quizzes/{id}/attempts` starts a retake with the questions shuffled.
- **Flashcards (UC-13/UC-16):** generate into the course deck, skipping duplicate fronts. `POST /flashcards/{id}/review {rating}` runs SM-2.
- **Summary (UC-14):** cached per material. Export is `text/markdown`.
- **Canvas (UC-03/UC-04, SD-1):**
  - **Connect:** `POST /canvas/token` checks the format, calls `GET /users/self` and counts the active courses. It then encrypts and stores the token, sets `import_status=running`, schedules the `import_canvas` background job and returns `{canvas_name, course_count}`.
  - **Import:**
    1. Fetch the courses, then each course's files, assignments and quizzes, following `Link` headers for pagination.
    2. Upsert on `canvas_id`.
    3. Download PDF/PPTX files that are new or whose `updated_at` is newer than the stored copy, put them in RustFS and run `process_material` for each.
    4. Set the status to `complete`.
- **Citation viewer (FR-15):** `GET /files/{id}` checks ownership and streams the RustFS object inline, so a PDF opens at `#page=N`. For PPTX, `GET /materials/{id}/chunks?page=N` returns the slide text and the modal shows a download link.
- **Dashboard (FR-11):** a single `GET /dashboard` call returns:
  - the four summary cards
  - deadlines for the next 14 days
  - the "Due today" list (cards due, and deadlines within 3 days)
  - weak topics from the last 5 attempts
  - the last 5 quiz results

### 4.4 REST API (matches SRS §3.2.1)

```
Auth        POST /auth/register  /auth/login  /auth/logout     GET /auth/me
Canvas      POST /canvas/token   POST /canvas/import   GET /canvas/status   DELETE /canvas/token
Courses     GET /courses   POST /courses   GET /courses/{id} (files + deadlines)   DELETE /courses/{id} (manual only)
Materials   POST /materials (multipart)   GET /materials?course_id=   DELETE /materials/{id}
            POST /materials/{id}/retry   GET /files/{id}   GET /materials/{id}/chunks?page=
Chat        POST /chat
Quizzes     POST /quizzes/generate   GET /quizzes/{id}   POST /quizzes/{id}/attempts
            POST /attempts/{id}/answers   POST /attempts/{id}/finish
Flashcards  POST /flashcards/generate   GET /flashcards/due?course_id=   PATCH /flashcards/{id}
            DELETE /flashcards/{id}   POST /flashcards/{id}/review
Summaries   POST /summaries/generate   GET /summaries/{id}   GET /summaries/{id}/export
Dashboard   GET /dashboard
Settings    GET /settings   PUT /settings   PUT /settings/password   DELETE /account
```

Errors are returned as `{"detail": "<plain-English message>"}` (NFR-09) with these status codes:

| Code | Meaning |
|---|---|
| 400 | validation error |
| 401 | not logged in |
| 404 | missing or not owned |
| 409 | duplicate email |
| 413 | file too large |
| 415 | unsupported file type |
| 429 | daily AI quota used up |
| 502 | Canvas or LLM failure |

---

## 5. Team split and working rules

Work is split into **end-to-end feature slices**: each person builds the backend *and* the frontend for their phases, so both of you touch every layer.

| | **Kareem** | **Fares** |
|---|---|---|
| Phases | P0 Foundation & Auth · P1 Courses & Materials · **P5 Canvas Integration** · P6 Dashboard & Account | **P2 AI Study Assistant** · P3 Practice Quizzes · P4 Flashcards & Summaries |
| Use cases | UC-01–UC-08, UC-17, UC-18 | UC-09–UC-16 |
| Background jobs | `process_material`, `import_canvas` | — (consumes indexed chunks) |
| Shared | P7 Hardening & Demo | P7 Hardening & Demo |

**Rule: one phase per merge to `main`, and only after it is tested.**
1. Each phase is built on its own branch (`phase/p2-ai-assistant`), created from the latest `main`.
2. Before merging, all of the following must hold:
   - `pnpm test` passes.
   - Every acceptance criterion of the phase has been checked by hand in the running app.
   - `pnpm stack` still starts everything.
3. Open a PR into `main` that contains **only that phase**. Tick its acceptance checklist in the PR description. **The other person reviews every PR.**
4. Merge only when the tests are green and the review is approved. **Never merge several phases to `main` in one push or PR.** If a branch is stacked on another unmerged phase, merge the earlier phase first, then rebase, re-test and merge the later one separately.
5. After each merge, the other person rebases onto `main` and runs `pnpm test`.
6. Nobody commits directly to `main`. A small fix on `main` gets its own tested and reviewed `fix/…` PR.

**Other rules:**
- **Migrations:** P0 creates **every ORM model and the initial migration**. Later migrations live in a phase branch and are rebased before merging, so there are never two Alembic heads.
- **Interfaces agreed in P0:**
  - `retrieval_service.search(user_id, query, course_id, material_id=None, k=6)` and `retrieval_service.chunks_for(material_ids)`. P0 adds stubs; Fares implements them in P2.
  - `ai_quota` dependency
  - `background_tasks.add_task(process_material, id)`

**Order and dependencies:**

```
P0 (Kareem) ─► P1 (Kareem) ─► P5 (Kareem) ─► P6 (Kareem) ─┐
                  │                                       ├─► P7 (both)
                  └─► P2 (Fares) ─► P3 (Fares) ─► P4 (Fares) ┘
```

- **While Kareem does P0 and P1**, Fares builds P2's LLM and prompt code and its unit tests against fake chunks, then finishes P2 once P1 is merged and real files are indexed.
- **P6** reads data from P3 and P4. Build it against `pnpm seed` data, and it works with real data once P3 and P4 are merged.

### First implementation (due 30 November)

Target **P0 + P1 + P2**, which gives a complete core flow:

| Use cases | Requirements |
|---|---|
| UC-01 Register, UC-02 Log In | FR-01–FR-03 |
| UC-06 Browse & Manage Courses (manual courses) | FR-12 |
| UC-08 Upload, UC-07 Process & Index | FR-13–FR-15 |
| UC-09 / UC-10 Ask AI Study Assistant with citations | FR-16, FR-17, FR-26 |

Everything else is listed as remaining work in the report's "First Implementation" section, together with the run instructions (`pnpm install && uv sync && cp .env.example .env && pnpm infra && pnpm migrate && pnpm dev`).

---

## 6. Antigravity model assignment

**Policy: Gemini models only.** Claude Opus 5.5 (Thinking) at **Medium** is used only as an escalation for a specific bug that Gemini 4 Neon could not fix. Models removed on 2026-11-30 (Claude Sonnet/Opus 4.6, GPT-OSS-120b, Gemini 3.8 Flash, Gemini 4 Argon) are not used.

| Difficulty | Meaning | Model | Thinking |
|---|---|---|---|
| ★☆☆ Easy | CRUD, UI wiring, docs, tests for clear code | **Gemini 4 Hydrogen** | Medium |
| ★★☆ Medium | Several files, clear spec, some integration | **Orchestrator** (top Gemini plans and reviews, Hydrogen codes) | Medium |
| ★★★ Hard | Cross-cutting setup, AI prompting quality | **Gemini 4 Neon** | High |

| Phase | Owner | Difficulty | Model |
|---|---|---|---|
| P0 Foundation & Auth | Kareem | ★★★ | Gemini 4 Neon (High) |
| P1 Courses & Materials | Kareem | ★★☆ | Orchestrator (Medium) |
| P2 AI Study Assistant | Fares | ★★★ | Gemini 4 Neon (High) — answer quality and citations matter most |
| P3 Practice Quizzes | Fares | ★★☆ | Orchestrator (Medium) |
| P4 Flashcards & Summaries | Fares | ★★☆ | Orchestrator (Medium) |
| P5 Canvas Integration | Kareem | ★★☆ | Orchestrator (Medium); escalate to Neon if stuck |
| P6 Dashboard & Account | Kareem | ★☆☆ | Gemini 4 Hydrogen (Medium) |
| P7 Hardening & Demo | Both | ★☆☆ | Gemini 4 Hydrogen (Medium) |

**Plan tiers:** Orchestrator and Neon need Google AI Pro (a trial works) or Ultra. On the free tier, use Gemini 4 Hydrogen with High thinking (Extra for ★★★), and give it one sub-task at a time.

**Saving quota:**
1. Start one conversation per phase. Attach §1–§4 plus that phase's section only.
2. Review the agent's plan before it writes code.
3. Split ★★★ phases into a backend run and a frontend run.
4. Send small fixes, lint errors, extra tests and UI tweaks to Hydrogen.
5. If the agent fails the same bug twice, move up one level: Hydrogen → Orchestrator → Neon → (Claude Opus 5.5, Medium, for that bug only).
6. Run the acceptance checks yourself; it costs no quota.

**How to brief the agent:** *"Implement phase Pn of IMPLEMENTATION_PLAN.md. Follow the §1 layer rules and the §4 design. Stop when every acceptance criterion of Pn passes; do not start other phases."*

---

## 7. Phases

### P0 — Foundation & Auth · Kareem · ★★★ · Gemini 4 Neon (High)

**Implements:** FR-01, FR-02, FR-03 · UC-01, UC-02 · NFR-12 (passwords), NFR-14, NFR-21

**Scope:**
- **Monorepo:** uv workspace, `apps/api`, `apps/web`, root `package.json` and `pnpm-workspace.yaml` (§3.2), `.env.example`, `.gitignore`. Move the SRS `.docx` files into `docs/`.
- **Docker Compose:** all services in §3.1, with healthchecks.
- **API core:**
  - `config.py` (pydantic-settings), async engine and session
  - `security.py` (bcrypt, JWT, Fernet)
  - `deps.py` (`current_user`, `ai_quota`)
  - error handlers that return `{"detail": …}`
- **Database:** **all 13 ORM models from §4.1** and the initial Alembic migration (`CREATE EXTENSION vector`, HNSW index).
- **Integrations:**
  - `storage.py`: full implementation, plus `ensure_bucket()` on startup
  - `llm.py`: chat and embeddings factory read from `.env`
  - stubs for `retrieval_service`
- **Background jobs:** `jobs/` package with stub `process_material` and `import_canvas` jobs that only log, and `recover_unfinished_jobs()` called on startup (§4.2).
- **Auth endpoints:**
  - `register`: EUI email domain from env, password rules, 409 on a duplicate email
  - `login`: generic error message
  - `logout`, `me`
- **Web:**
  - Tailwind + shadcn/ui, `lib/api.ts`, rewrites
  - Login and Register screens (SRS Fig. 3.1)
  - the `(app)` sidebar shell (Dashboard, Courses, AI Assistant, Quizzes, Flashcards, Summaries, Settings) with a route guard and placeholder pages
  - after login, go to `/canvas` (placeholder with "Skip for now") if Canvas isn't connected, otherwise to `/dashboard`
- **Tests:** auth service and API tests, plus a test-database fixture.

**Acceptance:**
- [ ] On a clean clone, `pnpm install && uv sync && pnpm infra && pnpm migrate && pnpm dev` works, and `pnpm stack` starts every container healthy.
- [ ] Register → `/canvas` placeholder → Skip → sidebar shell. A refresh keeps the session, and logout returns to `/login`.
- [ ] A wrong password shows a generic message; a duplicate email gives 409; a non-EUI email is rejected.
- [ ] The cookie is httpOnly, and requests without it get 401.
- [ ] The RustFS bucket exists after startup.
- [ ] `pnpm test` passes.

### P1 — Courses & Materials · Kareem · ★★☆ · Orchestrator (Medium)

**Implements:** FR-12 (manual courses, Files tab), FR-13, FR-14, FR-15 · UC-06, UC-07, UC-08 · NFR-04, NFR-11, NFR-17

**Scope:**
- **Courses:** list, add a manual course (name, optional code), delete a manual course, and detail with the Files tab (the Deadlines tab is filled in P5).
- **Parsers:** `extract(bytes, mime) -> list[Page(number, text)]` for PDF and PPTX, with a 120 s limit per file.
- **Materials service:**
  - upload: content-type check, size limit, ≤ 10 files, sha256 duplicate check → RustFS → DB → schedule `process_material`
  - list, delete, retry
  - `process_material`: status transitions, chunking, batched embeddings, chunk inserts
- **Real `process_material` job** and the startup re-run of unfinished materials.
- **Citation viewer:** `GET /files/{id}` streaming and `GET /materials/{id}/chunks?page=` for the slide text.
- **Web:**
  - Courses list with "Add course"
  - Course Detail (Fig. 3.4) Files tab with source and status badges; per-file action buttons disabled until P3/P4
  - Upload screen (Fig. 3.5) with a polling queue
- **Tests:** parsers with small fixture files, page numbering, status transitions using fake embeddings, 413/415/duplicate, ownership 404.

**Acceptance:**
- [ ] A 20-slide PPTX and a PDF both reach `indexed`, and their chunks carry the right `page_or_slide`.
- [ ] A scanned PDF ends as `failed – no text found`. A `.docx` gets 415, a file over 50 MB gets 413, and uploading the same file twice shows "Already uploaded".
- [ ] `/api/files/{id}#page=3` opens the PDF at page 3, and another user gets 404.
- [ ] Stopping the API mid-processing and starting it again finishes the file.

### P2 — AI Study Assistant · Fares · ★★★ · Gemini 4 Neon (High)

**Implements:** FR-15 (source tags), FR-16, FR-17, FR-26 · UC-09, UC-10 · NFR-02, NFR-16, NFR-18

**Scope:**
- **`retrieval_service`:** `search(user_id, query, course_id, material_id=None, k=6)` with a similarity threshold, and `chunks_for(material_ids, mode="spread"|"ordered")`. P3 and P4 reuse both.
- **Chat service:**
  - prompt: answer only from the sources, cite them as `[S#]`, say when the answer isn't there
  - no LLM call when nothing passes the threshold
  - `ai_quota` dependency (429), counting only successful answers
- **`POST /chat`** → `{found, answer, sources}`.
- **Web:** Assistant screen (Fig. 3.6) with:
  - course and optional file selectors
  - message list
  - source chips that open the PDF at the cited page, or a modal with the PPTX slide text
  - remaining-requests counter
  - error states for 400, 429 and 502
  - "Ask AI" on Course Detail opens the Assistant with the scope pre-selected
- **Tests:** the scope filter never returns another user's chunks, the prompt builder, the not-found path makes no LLM call, quota 429, and failed calls are not counted.

**Acceptance:**
- [ ] A question about an uploaded file returns an answer with `[S1]`-style citations, and clicking one opens the right file at the right page or slide.
- [ ] An out-of-scope question returns "I couldn't find this in your materials", and the counter doesn't change.
- [ ] Scoping to one file cites only that file.
- [ ] At quota, the API returns 429 and the UI shows a friendly message.
- [ ] Logged prompts contain no names, emails or tokens.

### P3 — Practice Quizzes · Fares · ★★☆ · Orchestrator (Medium)

**Implements:** FR-18, FR-19, FR-20 · UC-11 (shared helper), UC-12, UC-15 · NFR-03, NFR-19

**Scope:**
- **`generate_structured` helper (UC-11):** quota, structured output, validation, one retry of invalid items, counting.
- **Quiz generation:** MCQ (4 options) and true/false, 5–20 questions, difficulty; fewer than 5 valid questions → nothing saved.
- **Attempts:** create, grade each answer on the server, finish (score and weak topics), retake with shuffled order.
- **Web:**
  - Quizzes screen (Fig. 3.7): generator form, one-question player with feedback, results with Retake and Back to Dashboard
  - enable the per-file "Quiz" button on Course Detail
- **Tests:** question validation, grading, weak-topic calculation, `FakeListChatModel` JSON, and answers never appearing in `GET /quizzes/{id}`.

**Acceptance:**
- [ ] Generate 10 mixed questions from one file → take the quiz → each answer shows correct/incorrect, an explanation and a source → score and weak topics are saved.
- [ ] The answers are not visible in any API response before submission.
- [ ] Retake shuffles the order and creates a new attempt.

### P4 — Flashcards & Summaries · Fares · ★★☆ · Orchestrator (Medium)

**Implements:** FR-21–FR-25 · UC-13, UC-14, UC-16 · NFR-03

**Scope:**
- **Flashcards:**
  - generate into the course deck (5–30 cards, skip duplicate fronts) using `generate_structured`
  - edit and delete cards
  - due queue per course; SM-2 review with a table-driven implementation
- **Summaries:** generate per material (cached) from ordered chunks, with key points, definitions and examples carrying slide ranges; export as Markdown.
- **Web:**
  - Flashcards screen (Fig. 3.8): deck selector, Generate, flip on click or Space, ratings, remaining counter, edit/delete
  - Summaries screen (Fig. 3.9): generate, view, export
  - enable the per-file "Flashcards" and "Summarize" buttons
- **Tests:** SM-2 table tests, duplicate skipping, summary caching (no second LLM call), export content.

**Acceptance:**
- [ ] Generating 15 cards from a file makes them all due today. Again → the card comes back in the same session; Easy → several days out.
- [ ] Generating the same cards again creates "No new cards".
- [ ] A summary shows sections with slide ranges, a second open does not call the LLM, and Export downloads a `.md` file.

### P5 — Canvas Integration · Kareem · ★★☆ · Orchestrator (Medium) → Neon if stuck

**Implements:** FR-06–FR-10, FR-12 (Deadlines tab) · UC-03, UC-04 · NFR-05, NFR-12 (token), NFR-15

**Scope:**
- **`canvas_client`:** Bearer auth, `per_page=100`, `Link` pagination, typed errors (`CanvasAuthError`, `CanvasRateLimited`), downloads, 10 s timeout, at most 5 concurrent requests.
- **`canvas_service`:**
  - connect: validate, encrypt, store, schedule `import_canvas` (or report no active courses)
  - status, disconnect
  - `import_canvas`: the flow in §4.3, with "already running" protection
- **Real `import_canvas` job** with retries.
- **Web:**
  - Canvas Connection screen (Fig. 3.2): guide, token field, Validate & Connect, status, Import Now, Disconnect, Skip for now
  - "Reconnect" banner when the token is invalid
  - Course Detail "Import from Canvas" button and Deadlines tab
- **Tests (`respx`):** 3-page pagination, 401 → invalid, rate limit → retry → `partial`, unchanged files skipped, re-import is idempotent.
- **Demo safety:** `scripts/seed.py --canvas-fixture` loads recorded Canvas JSON and sample files.

**Acceptance:**
- [ ] With a real EUI token: connect shows the right name and course count, the import brings in courses, PDF/PPTX files and due dates, and the files reach `indexed`.
- [ ] A second import downloads nothing unchanged and creates no duplicates.
- [ ] A revoked token gives a clear error and the Reconnect banner.
- [ ] The token never appears in a response or log line, and it is stored encrypted (checked with `psql`).

### P6 — Dashboard & Account · Kareem · ★☆☆ · Gemini 4 Hydrogen (Medium)

**Implements:** FR-04, FR-05, FR-11 · UC-05, UC-17, UC-18

**Scope:**
- **`GET /dashboard`** (§4.3).
- **Settings:** name, change password, Canvas section reusing the P5 endpoints, Log Out.
- **`DELETE /account`:** requires the password, cascades through the DB, deletes the RustFS prefix.
- **Web:**
  - Dashboard (Fig. 3.3): 4 cards, deadlines, Due today, weak topics with Practise (opens the quiz generator pre-filled), recent quizzes
  - Settings (Fig. 3.10)
- **Seed:** `pnpm seed` creates a demo account with a course, files, attempts and cards.
- **Tests:** dashboard aggregates against seed data, wrong-password deletion refused, deletion removes everything.

**Acceptance:**
- [ ] The dashboard numbers match SQL on the seed data, and Practise opens a pre-filled generator.
- [ ] Name and password changes are validated.
- [ ] Delete account means the user can't log in, the RustFS prefix is empty and the DB rows are gone.

### P7 — Hardening & Demo · Both · ★☆☆ · Gemini 4 Hydrogen (Medium)

**Scope:**
- **Split:**
  - Kareem: test gaps in P0/P1/P5/P6, empty and error states
  - Fares: test gaps in P2/P3/P4, loading states in the AI screens
  - Together: README (setup, `.env`, pnpm commands, architecture), demo script, final `pnpm stack` rehearsal
- **Responsiveness:** check every screen at 360, 768 and 1440 px (NFR-06), with the sidebar collapsing into a drawer on mobile.
- **Fallback:** a `pg_dump` plus a RustFS snapshot of a fully imported account.

**Acceptance:**
- [ ] A clean clone → `cp .env.example .env` → `pnpm stack && pnpm migrate && pnpm seed` gives a working demo account.
- [ ] `pnpm test` is green and service-layer coverage is ≥ 60% (NFR-20).
- [ ] The 10-minute demo runs twice in a row without errors.

---

## 8. Demo script (≈10 min)

1. Register → Connect Canvas (or the seeded fixture) → courses, files and deadlines appear.
2. Course Detail → statuses → upload a PPTX → `extracting → embedding → indexed`.
3. AI Assistant → question → answer with citations → click a citation to open the slide. Then an out-of-scope question → "not found".
4. Generate a quiz → answer 3 questions with feedback → results and weak topics.
5. Generate flashcards → review with Again/Good.
6. Summarize a file → Export.
7. Dashboard → Due today, weak topics → Practise.
8. Architecture slide: layers, background jobs, RustFS, pgvector.

## 9. Risks

| Risk | Mitigation |
|---|---|
| EUI Canvas blocks student tokens or the token expires | Test it first in P5; keep the Canvas fixture seed and the DB + RustFS snapshot; manual courses work without Canvas |
| LLM cost or latency | Low `AI_DAILY_QUOTA`, a small model, demo files processed in advance |
| A long job slows the API | Parsing runs in a thread; jobs are small and the app has one user at a time in the demo |
| RustFS is a young project | Pinned tag; only standard S3 calls, so MinIO is a `.env` swap |
| Two people editing migrations | All models are created in P0; later migrations are rebased before merge |
| Running out of model quota | Gemini-first assignment and the §6 quota rules |
