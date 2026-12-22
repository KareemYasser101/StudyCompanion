# StudyCompanion: script, demo plan and checklist

Final discussion, Wed 23 Dec 2026, slot 10:40–11:10. Talk 13:25 (limit 15:00), the rest is Q&A.

Open `docs/presentation/index.html` in Chrome or Edge. It works offline.

| Key | Action |
|---|---|
| `→` / `Space` / `PageDown` | Next slide |
| `←` / `PageUp` | Previous slide |
| `O` | Switch between Option A (early demo) and Option B (closing demo) |
| `P` | Presenter window: script, planned time and timer. Drag it to the laptop screen |
| `B` | On the demo slide: backup screenshots (`→` / `←` to move, `Esc` to close) |
| `Z` or click | Enlarge a diagram (click again for full size, `Esc` to close) |
| `F` | Fullscreen |
| `Home` / `End` | First / last slide |

---

## 1. Timing

Speakers follow the feature split in `IMPLEMENTATION_PLAN.md`. To change them, edit the name in the table and in the slide's `data-speaker`.

| Slide | Speaker | Length | A starts | B starts |
|---|---|---|---|---|
| Title | Kareem | 0:10 | 0:00 | 0:00 |
| Team | Kareem | 0:25 | 0:10 | 0:10 |
| Project idea | Fares | 0:35 | 0:35 | 0:35 |
| Problem and solution | Fares | 0:55 | 1:10 | 1:10 |
| **Live demo** | Both | **4:20** | **2:05** | **8:55** |
| Scope | Kareem | 0:40 | 6:25 | 2:05 |
| Functional requirements | Kareem | 1:00 | 7:05 | 2:45 |
| Non-functional requirements | Kareem | 0:50 | 8:05 | 3:45 |
| Block diagram | Kareem | 0:20 | 8:55 | 4:35 |
| Architecture | Kareem | 0:45 | 9:15 | 4:55 |
| Use cases | Fares | 0:20 | 10:00 | 5:40 |
| Sequence diagram | Fares | 0:45 | 10:20 | 6:00 |
| Database (ERD) | Fares | 0:20 | 11:05 | 6:45 |
| Class diagram | Fares | 0:20 | 11:25 | 7:05 |
| Test results | Kareem | 0:45 | 11:45 | 7:25 |
| Traceability | Kareem | 0:30 | 12:30 | 8:10 |
| Retrospective | Fares | 0:15 | 13:00 | 8:40 |
| Close | Fares | 0:10 | 13:15 | 13:15 |
| **End** | | **13:25** | | |

**Use Option A.** The TA sees the app working before the requirements and diagrams, and a demo problem can't eat the ending. Use Option B only if the TA asks for documentation first.

**If you are late:** skip the Block diagram and Retrospective, and cover only stage 2 of the sequence diagram. That saves about 1:05.

---

## 2. Slide script

**Title (0:10, Kareem).** Good morning. We're presenting StudyCompanion, our CSE 321 project.

**Team (0:25, Kareem).** We're a team of two. I'm Kareem. I took the foundation and login, courses and uploads, Canvas, and the dashboard. Fares took the AI assistant, quizzes, flashcards and summaries. We did testing and hardening together.

**Project idea (0:35, Fares).** StudyCompanion is a web app for EUI students. You bring in your own lecture files, by upload or from Canvas, and it helps you study from them: ask questions, take quizzes, review flashcards and read summaries. The AI works from your lectures, and it shows you where each answer came from.

**Problem and solution (0:55, Fares).** Before an exam, lectures are spread over Canvas and downloads. A general chatbot can answer, but it doesn't know what your professor taught and you can't check its source. Rereading slides also doesn't tell you what you're weak at. So answers here carry a source like S1 that opens the exact slide. If your files don't cover the question, the app says so. Quizzes mark any topic under 60 percent as weak, a spaced-repetition algorithm decides when each flashcard comes back, and Canvas brings in courses, files and deadlines.

*Option A: "Let's show you." Go to the demo.*

**Scope (0:40, Kareem).** We built it in eight phases, P0 to P7. Foundation and login came first, then courses and uploads, because everything else needs indexed files. Then the assistant, quizzes, flashcards and summaries, Canvas, the dashboard, and finally hardening. All eight are in the final version.

**Functional requirements (1:00, Kareem).** There are 26 functional requirements in seven groups. Accounts accept EUI emails only. Canvas connects with a personal token and imports courses, files and deadlines. Materials covers upload, processing and the dashboard. The assistant answers from indexed files with citations. Quizzes have 5 to 20 questions, and the correct answers stay on the server until you submit. Flashcards use four ratings to set the next review. Summaries are saved, so reopening one costs nothing. Every student gets 50 AI requests a day.

**Non-functional requirements (0:50, Kareem).** There are 21, and I'll pick what the code enforces. Security: bcrypt passwords, encrypted Canvas tokens, HTTP-only cookies. Isolation: asking for another student's file returns 404. Reliability: if the server restarts during processing, stuck files are picked up again. Maintainability: clear layers and 88 percent test coverage. Our response-time numbers are targets; we haven't load-tested them.

**Block diagram (0:20, Kareem).** The browser talks to Next.js, Next.js talks to FastAPI. FastAPI uses PostgreSQL and object storage, and calls two kinds of outside service: Canvas and the AI providers.

**Architecture (0:45, Kareem).** Inside the backend, routers handle HTTP, services hold the rules, and repositories and integrations reach the database and outside APIs. Follow one question: we check the session and quota, search the student's own chunks with pgvector, build a prompt from the matches only, call the model, then return the answer with its sources.

**Use cases (0:20, Fares).** 18 use cases, with the student as the main actor and Canvas and the AI provider as supporting actors. Processing a file and retrieving content are shared, so other use cases include them.

**Sequence diagram (0:45, Fares).** This one diagram covers the whole system in three stages. First, the student signs in and adds files from Canvas or by upload, and a background job splits and indexes them. Second, the student asks a question. Look at the alternative here: if no chunk is close enough, we answer "not found" without calling the model and without using quota. Otherwise only the matching chunks go into the prompt. Third, quizzes, flashcards and summaries are generated from the same indexed chunks, validated, then saved.

**Database (0:20, Fares).** 13 tables. Text chunks sit next to their vectors in PostgreSQL, so we don't need a separate vector database. Deleting a user cascades to everything they own.

**Class diagram (0:20, Fares).** The same entities as classes, with the service layer below. Services depend on integrations, so changing the AI provider doesn't touch the rest.

**Test results (0:45, Kareem).** 73 automated tests, all passing, in about 20 seconds. They run against a real PostgreSQL test database, with fake AI providers so results are repeatable. The tests ran 2,807 of the 3,203 executable lines in our backend, which is 88 percent. 100 percent would mean every backend line ran. The web frontend isn't counted. Testing found real problems: a seed script crash, coverage being under-counted, a frontend build error and a missing summary failure test. All four are fixed. The suite doesn't drive the browser; we checked the screens by hand.

**Traceability (0:30, Kareem).** Every use case links to at least one success test and one exception test. For example, UC-09, Ask AI, has TC-15 for a cited answer, and TC-16 and TC-17 for not found and provider failure.

**Retrospective (0:15, Fares).** The clear split and early testing worked. Documentation came late and we merged before reviewing together, so next time review comes first.

**Close (0:10, Fares).** That's StudyCompanion. Thank you, we're ready for your questions.

---

## 3. Live demo (4:20)

Log in **before** the talk and leave the Dashboard open. Fares drives. Account: `demo@students.eui.edu.eg` / `StudyPass123!`

| # | Time | Speaker | Do | Say |
|---|---|---|---|---|
| 1 | 0:25 | Kareem | **Dashboard.** Point at cards due, next deadline and weak topics | "This is the start of a study day: 4 cards due, the next deadline, and two weak topics from earlier quizzes: Thrashing and Page Replacement." |
| 2 | 0:45 | Kareem | **Courses → Software Engineering → Upload Material.** Choose `docs/presentation/Lecture_08_Software_Testing.pdf`, click **Upload & Process**, scroll to the queue | "The file is checked by its content, stored, split into chunks and embedded in the background. Now it's Indexed, so the AI can use it." |
| 3 | 1:05 | Fares | **AI Assistant**, Operating Systems. Ask `What is thrashing and how can it be prevented?` Click the **[S1] chip under Sources**. Close it. Ask `What is the capital of Australia?` | "The answer comes from the lecture, and S1 opens slide 3, where it's written." Then: "It knows the capital of Australia, but that isn't in my lectures, so it says so." |
| 4 | 0:45 | Fares | **Quizzes.** Course Software Engineering, tick only the testing lecture, **5** questions, **Generate & Start Quiz**. Answer one wrong, submit, point at the explanation. **Exit Quiz** | "These questions come from the file we just uploaded. A wrong answer gives the correct one, the reason and the page. Topics under 60 percent become the weak topics you saw." |
| 5 | 0:25 | Fares | **Flashcards**, Operating Systems. Press `Space`, then `3` (Good) | "I rate how well I remembered, and SM-2 sets the next review date." |
| 6 | 0:20 | Fares | **Summaries.** Open the saved Virtual Memory summary, click **Export (.md)** | "Sections with slide ranges, saved after the first time, and exported as Markdown." |
| 7 | 0:20 | Kareem | **Canvas Sync.** Point at the status and last sync. **Don't click anything** | "We only read from Canvas, and the token is encrypted in the database. This demo account uses sample Canvas data." |
| 8 | 0:15 | Kareem | **Settings.** Scroll once | "Name, password, Canvas connection, and deleting the account with all its data." |

**Don't click:**
- **Import Now** or **Disconnect** on Canvas. The demo account holds a sample token that the real Canvas won't accept.
- The inline `【S1】` in the answer text. The model sometimes writes it with these brackets and the app doesn't turn them into links. The chips under **Sources** always work.

**If something fails:** wait 5 seconds, go back to the deck, press `B` and continue on the screenshots with the same words. Don't debug in front of the TA.

---

## 4. Readiness checklist

### Tonight
- [ ] Both of you rehearse once with a timer, including the demo. If you rehearse the upload, **delete `Lecture_08_Software_Testing.pdf` from the course afterwards**: a duplicate file in the same course isn't processed again. Also delete any rehearsal files from Downloads.
- [ ] Agree on who built what (Team slide). See the note in question 10.
- [ ] Record the demo once as a video (phone or screen recorder).
- [ ] Copy the whole `docs/presentation/` folder to a USB stick and to the second laptop.
- [ ] Charge both laptops. Pack the charger and an HDMI/USB-C adapter.

### Morning, by 10:15
```bash
pnpm infra                      # PostgreSQL and RustFS
pnpm migrate
pnpm seed                       # safe to run again; refreshes deadlines
env -u NODE_ENV pnpm dev        # plain "pnpm dev" if NODE_ENV isn't set in your shell
```
- [ ] http://localhost:3000 opens and the demo login works
- [ ] http://localhost:8000/docs opens
- [ ] Dashboard shows cards due and weak topics. If you rated cards while rehearsing, fewer will be due; use **All Cards** or change the sentence
- [ ] Summaries shows a saved Virtual Memory summary. The seed doesn't create it; if it's missing, generate it once
- [ ] Ask one question in the Assistant to prove the internet and API keys work
- [ ] Visit every demo page once, so the dev server has compiled them
- [ ] Phone hotspot ready, because Groq and Gemini need internet
- [ ] Notifications off, browser zoom 100–110%, sleep disabled

### Fallbacks, in order
1. **Wi-Fi fails:** phone hotspot.
2. **Groq fails, internet works:** set `LLM_PROVIDER=fake` in `.env` and restart. Search stays real. The Assistant returns the matching excerpt with a citation, and quizzes, cards and summaries are placeholder text. Say so.
3. **No internet or Gemini fails:** press `B` in the deck. Dashboard, flashcard review, saved summaries and quiz retakes still work live. **Don't switch to `EMBEDDING_PROVIDER=fake` for the Assistant:** fake vectors don't match the stored ones, so every question returns "not found".
4. **Laptop fails:** second laptop with the deck folder and the video.

### Keep open for Q&A
| Tab or window | For |
|---|---|
| The deck | Diagrams, press `Z` |
| http://localhost:3000 | The app, logged in |
| http://localhost:8000/docs | The API |
| `docs/EUI_Study_Companion_Deliverable5_Final.docx` | Ch. 4 requirements, Ch. 5 use cases and sequence diagram, Ch. 6 architecture, Ch. 7 testing |
| `docs/testing/pytest_report.txt` | Test evidence |
| https://github.com/KareemYasser101/StudyCompanion | Code and history |
| Editor: `apps/api/src/api/services/chat_service.py` | Grounded prompt and citations |
| Editor: `apps/api/src/api/services/retrieval_service.py` | Search filtered by user |
| Terminal in the repo | `pnpm test`, about 20 seconds. It uses a separate `study_test` database |

---

## 5. Likely questions

**1. How do you stop the AI from making things up?**
Two checks. Search only accepts chunks above a similarity threshold; if none pass, we return "not found" without calling the model. If some pass, the prompt says to use only those excerpts, cite them, and reply `NOT_FOUND` if they aren't enough. This lowers the risk but doesn't remove it, which is why the student can open the source.

**2. Why PostgreSQL with pgvector and not a separate vector database?**
One database to run and back up. A single query can filter by student and course and rank by similarity, and deleting a user deletes their vectors too. An HNSW index keeps the search fast.

**3. How is one student's data kept from another?**
The user id comes from the session cookie, never from the request body, and queries filter by it. Another student's id returns 404, so you can't tell whether it exists. Tests cover this for courses, files, quizzes, summaries and the dashboard.

**4. How are passwords and Canvas tokens stored?**
Passwords are hashed with bcrypt, cost 12, so they can't be reversed. Canvas tokens must be reused, so they're encrypted with Fernet and never returned by the API. The session is a 24-hour JWT in an HTTP-only, SameSite=Lax cookie.

**5. Why a layered architecture?**
Each layer has one job: routers do HTTP, services do rules, repositories do database access, integrations do outside APIs. It also makes testing easier: we replace the AI provider with a fake and the services don't change.

**6. What happens if the server stops while a file is processing?**
The status is saved in the database. On startup, stuck files are processed again and an interrupted Canvas import is marked failed so the student can restart it. We use FastAPI background tasks; with many users we'd move to a proper job queue.

**7. How does SM-2 work?**
Each card has an interval, a repetition count and an ease factor. Again resets it, and Hard, Good and Easy push the next review further away by different amounts. Hard cards come back sooner.

**8. How did you test, and what isn't tested?**
73 pytest tests, unit and API level, on a real PostgreSQL test database with fake AI providers. They run 88 percent of the backend's executable lines (2,807 of 3,203, measured with coverage.py). That shows which code ran, not that it has no bugs. Not automated: the browser UI, load and performance targets, and AI answer quality on a large question set. Next would be Playwright tests and a scored question set.

**9. Is this ready for real users?**
It meets the project scope and runs locally. Before deploying we'd add HTTPS with secure cookies, a job queue, monitoring, load tests, and Canvas OAuth in place of personal tokens.

**10. How did you split and review the work?**
By feature, as in the implementation plan, with shared testing. The first phases went through pull requests; later ones were often merged before a joint review. We wrote that in our retrospective, and the action was mandatory peer review.
*Before you present: the plan gives P3 and P4 to Fares and P6 to Kareem, but the commits for P3–P5 are Kareem's and P6 is Fares's. If the TA opens the history they'll see that, so agree on what's accurate and fix the Team slide if needed.*

**If you see a number mismatch:** Deliverable 5 gives the similarity threshold as 0.35, but the code and `.env.example` use 0.30. Say 0.30 is the current setting.
