"use client";

import {
  ArrowRight,
  Award,
  CheckCircle2,
  ExternalLink,
  FileText,
  HelpCircle,
  Loader2,
  RotateCcw,
  Sparkles,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { SlideCitationModal } from "@/components/assistant/slide-citation-modal";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ApiError,
  type AttemptAnswerResponse,
  type AttemptFinishResponse,
  chatApi,
  type ChatQuota,
  type ChatSource,
  type Course,
  coursesApi,
  type Material,
  materialsApi,
  quizzesApi,
  type QuizListItem,
  type QuizQuestionPublic,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const PPTX_MIME =
  "application/vnd.openxmlformats-officedocument.presentationml.presentation";

interface ActiveSession {
  quizId: string;
  attemptId: string;
  title: string;
  difficulty: string;
  questions: QuizQuestionPublic[];
  currentIndex: number;
  selectedOption: string | null;
  feedback: AttemptAnswerResponse | null;
  answeredCount: number;
  correctCount: number;
}

export function QuizzesClient({ initialQuizId }: { initialQuizId?: string }) {
  const searchParams = useSearchParams();
  const initialCourseParam = searchParams.get("course_id") ?? "";
  const initialMaterialParam = searchParams.get("material_id") ?? "";
  const initialTitleParam = searchParams.get("title") ?? "";

  const [courses, setCourses] = useState<Course[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<string>(initialCourseParam);
  const [materials, setMaterials] = useState<Material[]>([]);
  const [selectedMaterialIds, setSelectedMaterialIds] = useState<string[]>(
    initialMaterialParam ? [initialMaterialParam] : [],
  );
  const [numQuestions, setNumQuestions] = useState<number>(10);
  const [questionType, setQuestionType] = useState<"mixed" | "mcq" | "tf">("mixed");
  const [difficulty, setDifficulty] = useState<"easy" | "medium" | "hard">("medium");
  const [customTitle, setCustomTitle] = useState<string>(initialTitleParam);

  const [quota, setQuota] = useState<ChatQuota | null>(null);
  const [pastQuizzes, setPastQuizzes] = useState<QuizListItem[]>([]);
  const [loadingInit, setLoadingInit] = useState(true);
  const [loadingMaterials, setLoadingMaterials] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [submittingAnswer, setSubmittingAnswer] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [retaking, setRetaking] = useState(false);

  const [session, setSession] = useState<ActiveSession | null>(null);
  const [results, setResults] = useState<{
    title: string;
    finish: AttemptFinishResponse;
  } | null>(null);

  const [slideSource, setSlideSource] = useState<ChatSource | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadQuizzes = useCallback(async () => {
    try {
      const list = await quizzesApi.list();
      setPastQuizzes(list);
    } catch {
      // ignore non-critical list failure
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      coursesApi.list(),
      chatApi.quota().catch(() => null),
      quizzesApi.list().catch(() => []),
    ])
      .then(([courseList, quotaData, quizList]) => {
        if (!active) return;
        setCourses(courseList);
        setQuota(quotaData);
        setPastQuizzes(quizList);
        if (!selectedCourseId && courseList.length > 0) {
          setSelectedCourseId(courseList[0].id);
        }
        setLoadingInit(false);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiError ? err.detail : "Could not load courses.");
          setLoadingInit(false);
        }
      });
    return () => {
      active = false;
    };
  }, [selectedCourseId]);

  useEffect(() => {
    if (!initialQuizId) return;
    let active = true;
    setError(null);
    quizzesApi
      .get(initialQuizId)
      .then(async (detail) => {
        if (!active) return;
        const attempt = await quizzesApi.createAttempt(detail.id);
        if (!active) return;
        setResults(null);
        setSession({
          quizId: detail.id,
          attemptId: attempt.attempt_id,
          title: detail.title,
          difficulty: detail.difficulty,
          questions: attempt.questions,
          currentIndex: 0,
          selectedOption: null,
          feedback: null,
          answeredCount: 0,
          correctCount: 0,
        });
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiError ? err.detail : "Could not open quiz.");
        }
      });
    return () => {
      active = false;
    };
  }, [initialQuizId]);

  useEffect(() => {
    if (!selectedCourseId) {
      setMaterials([]);
      return;
    }
    let active = true;
    setLoadingMaterials(true);
    materialsApi
      .list(selectedCourseId)
      .then((list) => {
        if (!active) return;
        const indexed = list.filter((m) => m.status === "indexed");
        setMaterials(indexed);
        setSelectedMaterialIds((prev) => {
          const valid = prev.filter((id) => indexed.some((m) => m.id === id));
          if (valid.length > 0) return valid;
          return indexed.map((m) => m.id);
        });
        setLoadingMaterials(false);
      })
      .catch(() => {
        if (active) {
          setMaterials([]);
          setLoadingMaterials(false);
        }
      });
    return () => {
      active = false;
    };
  }, [selectedCourseId]);

  function toggleMaterial(id: string) {
    setSelectedMaterialIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  }

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCourseId) {
      setError("Please select a course.");
      return;
    }
    if (selectedMaterialIds.length === 0) {
      setError("Select at least one indexed material to generate a quiz.");
      return;
    }
    setGenerating(true);
    setError(null);
    setResults(null);
    try {
      const res = await quizzesApi.generate({
        course_id: selectedCourseId,
        material_ids: selectedMaterialIds,
        num_questions: numQuestions,
        question_type: questionType,
        difficulty,
        title: customTitle.trim() || undefined,
      });
      setQuota((prev) =>
        prev
          ? { ...prev, remaining: res.remaining_quota, used: prev.limit - res.remaining_quota }
          : null,
      );
      setSession({
        quizId: res.quiz_id,
        attemptId: res.attempt_id,
        title: res.title,
        difficulty: res.difficulty,
        questions: res.questions,
        currentIndex: 0,
        selectedOption: null,
        feedback: null,
        answeredCount: 0,
        correctCount: 0,
      });
      await loadQuizzes();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Could not generate quiz right now. Please try again.",
      );
    } finally {
      setGenerating(false);
    }
  }

  async function handleSubmitAnswer() {
    if (!session || !session.selectedOption) return;
    const currentQ = session.questions[session.currentIndex];
    setSubmittingAnswer(true);
    setError(null);
    try {
      const feedback = await quizzesApi.submitAnswer(
        session.attemptId,
        currentQ.id,
        session.selectedOption,
      );
      setSession((prev) =>
        prev
          ? {
              ...prev,
              feedback,
              answeredCount: prev.answeredCount + 1,
              correctCount: prev.correctCount + (feedback.is_correct ? 1 : 0),
            }
          : null,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not grade your answer.");
    } finally {
      setSubmittingAnswer(false);
    }
  }

  async function handleNextOrFinish() {
    if (!session) return;
    const isLast = session.currentIndex >= session.questions.length - 1;
    if (!isLast) {
      setSession((prev) =>
        prev
          ? {
              ...prev,
              currentIndex: prev.currentIndex + 1,
              selectedOption: null,
              feedback: null,
            }
          : null,
      );
      return;
    }

    setFinishing(true);
    setError(null);
    try {
      const finish = await quizzesApi.finishAttempt(session.attemptId);
      setResults({ title: session.title, finish });
      setSession(null);
      await loadQuizzes();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not finish quiz attempt.");
    } finally {
      setFinishing(false);
    }
  }

  async function handleRetake(quizId: string, title?: string, diff?: string) {
    setRetaking(true);
    setError(null);
    try {
      const [detail, attempt] = await Promise.all([
        title && diff ? Promise.resolve(null) : quizzesApi.get(quizId),
        quizzesApi.createAttempt(quizId),
      ]);
      setResults(null);
      setSession({
        quizId,
        attemptId: attempt.attempt_id,
        title: title ?? detail?.title ?? "Practice Quiz",
        difficulty: diff ?? detail?.difficulty ?? "medium",
        questions: attempt.questions,
        currentIndex: 0,
        selectedOption: null,
        feedback: null,
        answeredCount: 0,
        correctCount: 0,
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not start quiz retake.");
    } finally {
      setRetaking(false);
    }
  }

  function renderSourceButton(source: ChatSource) {
    const isPptx = source.mime === PPTX_MIME;
    const loc = isPptx ? `Slide ${source.page_or_slide}` : `p.${source.page_or_slide}`;
    if (isPptx) {
      return (
        <button
          type="button"
          onClick={() => setSlideSource(source)}
          className="inline-flex items-center gap-1.5 rounded-md border bg-white px-2.5 py-1 text-xs font-medium text-primary hover:bg-primary/5"
        >
          <FileText className="h-3.5 w-3.5" />
          {source.filename} · {loc}
        </button>
      );
    }
    return (
      <a
        href={`/api/files/${encodeURIComponent(source.material_id)}#page=${source.page_or_slide}`}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center gap-1.5 rounded-md border bg-white px-2.5 py-1 text-xs font-medium text-primary hover:bg-primary/5"
      >
        <FileText className="h-3.5 w-3.5" />
        {source.filename} · {loc}
        <ExternalLink className="h-3 w-3" />
      </a>
    );
  }

  // ---- ACTIVE QUIZ PLAYER ----
  if (session) {
    const currentQ = session.questions[session.currentIndex];
    const progressPct = Math.round(
      ((session.currentIndex + (session.feedback ? 1 : 0)) / session.questions.length) * 100,
    );
    const isLast = session.currentIndex >= session.questions.length - 1;

    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold tracking-tight">{session.title}</h1>
            <p className="text-xs text-muted-foreground">
              Question {session.currentIndex + 1} of {session.questions.length} ·{" "}
              <span className="capitalize">{session.difficulty}</span>
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={() => setSession(null)}>
            Exit Quiz
          </Button>
        </div>

        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
          <div
            className="h-full bg-primary transition-all"
            style={{ width: `${progressPct}%` }}
          />
        </div>

        {error ? <Alert variant="destructive">{error}</Alert> : null}

        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="outline">
                {currentQ.type === "tf" ? "True / False" : "Multiple Choice"}
              </Badge>
              <Badge variant="secondary">{currentQ.topic}</Badge>
            </div>
            <CardTitle className="mt-2 text-lg leading-snug">
              {currentQ.question}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {currentQ.options.map((opt) => {
              const isSelected = session.selectedOption === opt;
              const fb = session.feedback;
              const isCorrectOption = fb && fb.correct_answer.toLowerCase() === opt.toLowerCase();
              const isWrongSelected = fb && isSelected && !fb.is_correct;

              return (
                <button
                  key={opt}
                  type="button"
                  disabled={Boolean(fb) || submittingAnswer}
                  onClick={() =>
                    setSession((prev) => (prev ? { ...prev, selectedOption: opt } : null))
                  }
                  className={cn(
                    "flex w-full items-center justify-between rounded-lg border px-4 py-3 text-left text-sm transition-colors",
                    !fb && isSelected && "border-primary bg-primary/5 font-medium text-primary",
                    !fb && !isSelected && "border-slate-200 bg-white hover:bg-slate-50",
                    isCorrectOption && "border-emerald-500 bg-emerald-50 font-medium text-emerald-900",
                    isWrongSelected && "border-red-400 bg-red-50 text-red-900",
                  )}
                >
                  <span>{opt}</span>
                  {isCorrectOption ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                  ) : isWrongSelected ? (
                    <XCircle className="h-4 w-4 shrink-0 text-red-600" />
                  ) : null}
                </button>
              );
            })}

            {session.feedback ? (
              <div
                className={cn(
                  "mt-4 space-y-2 rounded-lg border p-4 text-sm",
                  session.feedback.is_correct
                    ? "border-emerald-200 bg-emerald-50/70 text-emerald-950"
                    : "border-red-200 bg-red-50/70 text-red-950",
                )}
              >
                <p className="font-semibold">
                  {session.feedback.is_correct
                    ? "Correct!"
                    : `Incorrect — correct answer: ${session.feedback.correct_answer}`}
                </p>
                <p className="leading-relaxed">{session.feedback.explanation}</p>
                {session.feedback.source?.material_id ? (
                  <div className="pt-1">{renderSourceButton(session.feedback.source)}</div>
                ) : null}
              </div>
            ) : null}
          </CardContent>
          <CardFooter className="flex justify-end gap-2">
            {!session.feedback ? (
              <Button
                onClick={handleSubmitAnswer}
                disabled={!session.selectedOption || submittingAnswer}
              >
                {submittingAnswer ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Checking...
                  </>
                ) : (
                  "Submit Answer"
                )}
              </Button>
            ) : (
              <Button onClick={handleNextOrFinish} disabled={finishing}>
                {finishing ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Calculating score...
                  </>
                ) : isLast ? (
                  "Finish & View Results"
                ) : (
                  <>
                    Next Question
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </Button>
            )}
          </CardFooter>
        </Card>

        <SlideCitationModal
          source={slideSource}
          onOpenChange={(open) => {
            if (!open) setSlideSource(null);
          }}
        />
      </div>
    );
  }

  // ---- RESULTS SCREEN ----
  if (results) {
    const { finish } = results;
    return (
      <div className="mx-auto max-w-2xl space-y-6">
        <Card>
          <CardHeader className="text-center">
            <div className="mx-auto mb-2 flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
              <Award className="h-6 w-6" />
            </div>
            <CardTitle className="text-2xl">{results.title}</CardTitle>
            <CardDescription>Quiz attempt completed and saved</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="rounded-lg border bg-slate-50 p-6 text-center">
              <p className="text-4xl font-bold text-primary">
                {Math.round(finish.score)}%
              </p>
              <p className="mt-1 text-sm text-muted-foreground">
                {finish.correct_count} out of {finish.total_questions} questions correct
              </p>
            </div>

            <div className="space-y-2">
              <h3 className="text-sm font-semibold text-slate-900">
                Weak Topics (&lt; 60% accuracy)
              </h3>
              {finish.weak_topics.length === 0 ? (
                <p className="text-sm text-emerald-700">
                  Great work! No weak topics detected in this attempt.
                </p>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {finish.weak_topics.map((topic) => (
                    <Badge key={topic} variant="destructive">
                      {topic}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          </CardContent>
          <CardFooter className="flex flex-wrap justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              <Button
                onClick={() => handleRetake(finish.quiz_id, results.title)}
                disabled={retaking}
              >
                <RotateCcw className="h-4 w-4" />
                {retaking ? "Preparing retake..." : "Retake Quiz (Shuffled)"}
              </Button>
              <Button variant="outline" onClick={() => setResults(null)}>
                Generate Another
              </Button>
            </div>
            <Link href="/dashboard">
              <Button variant="ghost">Back to Dashboard</Button>
            </Link>
          </CardFooter>
        </Card>
      </div>
    );
  }

  // ---- GENERATOR & PAST QUIZZES ----
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Practice Quizzes</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Generate grounded MCQ and True/False quizzes from your indexed lecture materials.
          </p>
        </div>
        {quota ? (
          <Badge variant="outline" className="px-3 py-1 text-xs">
            Daily AI requests remaining: {quota.remaining} / {quota.limit}
          </Badge>
        ) : null}
      </div>

      {error ? <Alert variant="destructive">{error}</Alert> : null}

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Sparkles className="h-5 w-5 text-primary" />
              Generate a New Quiz
            </CardTitle>
            <CardDescription>
              Choose a course, materials, question count (5–20), type, and difficulty.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {loadingInit ? (
              <p className="text-sm text-muted-foreground">Loading courses...</p>
            ) : courses.length === 0 ? (
              <div className="space-y-3 text-sm text-muted-foreground">
                <p>Add a course and upload indexed lecture files before generating a quiz.</p>
                <Link href="/courses">
                  <Button variant="outline" size="sm">Go to Courses</Button>
                </Link>
              </div>
            ) : (
              <form onSubmit={handleGenerate} className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="quiz-course">Course</Label>
                  <select
                    id="quiz-course"
                    value={selectedCourseId}
                    onChange={(e) => {
                      setSelectedCourseId(e.target.value);
                      setSelectedMaterialIds([]);
                    }}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  >
                    {courses.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} {c.code ? `(${c.code})` : ""}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1.5">
                  <Label>Indexed Materials</Label>
                  {loadingMaterials ? (
                    <p className="text-xs text-muted-foreground">Loading materials...</p>
                  ) : materials.length === 0 ? (
                    <p className="text-xs text-amber-700">
                      No indexed materials found in this course yet. Upload PDF/PPTX files first.
                    </p>
                  ) : (
                    <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-md border bg-slate-50 p-3">
                      {materials.map((m) => (
                        <label
                          key={m.id}
                          className="flex cursor-pointer items-center gap-2 text-sm"
                        >
                          <input
                            type="checkbox"
                            checked={selectedMaterialIds.includes(m.id)}
                            onChange={() => toggleMaterial(m.id)}
                            className="h-4 w-4 rounded border-slate-300"
                          />
                          <span className="truncate">{m.filename}</span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>

                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="quiz-count">Questions (5–20)</Label>
                    <Input
                      id="quiz-count"
                      type="number"
                      min={5}
                      max={20}
                      value={numQuestions}
                      onChange={(e) =>
                        setNumQuestions(
                          Math.min(20, Math.max(5, Number(e.target.value) || 5)),
                        )
                      }
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="quiz-type">Question Type</Label>
                    <select
                      id="quiz-type"
                      value={questionType}
                      onChange={(e) =>
                        setQuestionType(e.target.value as "mixed" | "mcq" | "tf")
                      }
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                    >
                      <option value="mixed">Mixed (MCQ + T/F)</option>
                      <option value="mcq">Multiple Choice</option>
                      <option value="tf">True / False</option>
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="quiz-diff">Difficulty</Label>
                    <select
                      id="quiz-diff"
                      value={difficulty}
                      onChange={(e) =>
                        setDifficulty(e.target.value as "easy" | "medium" | "hard")
                      }
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                    >
                      <option value="easy">Easy</option>
                      <option value="medium">Medium</option>
                      <option value="hard">Hard</option>
                    </select>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="quiz-title">Optional Quiz Title</Label>
                  <Input
                    id="quiz-title"
                    placeholder="e.g. Midterm Review — Virtual Memory"
                    value={customTitle}
                    onChange={(e) => setCustomTitle(e.target.value)}
                  />
                </div>

                <Button
                  type="submit"
                  className="w-full"
                  disabled={generating || materials.length === 0 || selectedMaterialIds.length === 0}
                >
                  {generating ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Generating Quiz...
                    </>
                  ) : (
                    <>
                      <HelpCircle className="h-4 w-4" />
                      Generate &amp; Start Quiz
                    </>
                  )}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="text-lg">Saved Quizzes</CardTitle>
            <CardDescription>Retake previous quizzes in shuffled order</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {pastQuizzes.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No quizzes generated yet. Create your first quiz on the left.
              </p>
            ) : (
              pastQuizzes.map((q) => (
                <div
                  key={q.id}
                  className="flex flex-col gap-2 rounded-lg border bg-slate-50/70 p-3"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium text-slate-900">{q.title}</p>
                    <Badge variant="outline" className="capitalize">
                      {q.difficulty}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>
                      {q.question_count} questions
                      {q.latest_score !== null
                        ? ` · Last: ${Math.round(q.latest_score)}%`
                        : ""}
                    </span>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleRetake(q.id, q.title, q.difficulty)}
                      disabled={retaking}
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Retake
                    </Button>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
