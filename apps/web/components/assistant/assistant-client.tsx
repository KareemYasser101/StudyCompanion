"use client";

import {
  AlertCircle,
  BookOpen,
  ExternalLink,
  FileText,
  Loader2,
  MessageSquare,
  SearchX,
  Send,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { SlideCitationModal } from "@/components/assistant/slide-citation-modal";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  ApiError,
  type ChatQuota,
  type ChatSource,
  chatApi,
  type Course,
  coursesApi,
  type Material,
  materialsApi,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const MAX_QUESTION_LEN = 2000;
const PPTX_MIME =
  "application/vnd.openxmlformats-officedocument.presentationml.presentation";

interface MessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  scopeLabel?: string;
  found?: boolean;
  sources?: ChatSource[];
}

function formatSourceChipLabel(source: ChatSource): string {
  const location =
    source.mime === PPTX_MIME
      ? `Slide ${source.page_or_slide}`
      : `p.${source.page_or_slide}`;
  return `[${source.label}] ${source.filename} · ${location}`;
}

function pdfHref(source: ChatSource): string {
  return `/api/files/${encodeURIComponent(source.material_id)}#page=${source.page_or_slide}`;
}

function injectCitationLinks(answer: string, byLabel: Map<string, ChatSource>): string {
  if (!byLabel.size) {
    return answer;
  }
  return answer
    .split(/(```[\s\S]*?```|`[^`\n]+`)/g)
    .map((segment) => {
      if (segment.startsWith("`")) {
        return segment;
      }
      return segment.replace(/\[([^\]]*\bS\d+\b[^\]]*)\]/g, (_match, inner: string) => {
        const linked = inner.replace(/\b(S\d+)\b/g, (token: string) =>
          byLabel.has(token) ? `[${token}](#citation-${token})` : token,
        );
        return `[${linked}]`;
      });
    })
    .join("");
}

function renderAnswerWithCitations(
  answer: string,
  sources: ChatSource[],
  onOpenPptx: (source: ChatSource) => void,
) {
  const byLabel = new Map(sources.map((s) => [s.label, s]));
  const markdown = injectCitationLinks(answer, byLabel);

  return (
    <div className="text-sm leading-relaxed text-slate-800">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => (
            <h1 className="mb-2 mt-3 text-base font-semibold text-slate-900 first:mt-0">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="mb-1.5 mt-3 text-sm font-semibold text-slate-900 first:mt-0">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="mb-1 mt-2.5 text-sm font-semibold text-slate-900 first:mt-0">
              {children}
            </h3>
          ),
          p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
          ul: ({ children }) => (
            <ul className="mb-2 list-disc space-y-1 pl-5 last:mb-0">{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className="mb-2 list-decimal space-y-1 pl-5 last:mb-0">{children}</ol>
          ),
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          blockquote: ({ children }) => (
            <blockquote className="mb-2 border-l-2 border-slate-300 pl-3 italic text-slate-700 last:mb-0">
              {children}
            </blockquote>
          ),
          pre: ({ children }) => (
            <pre className="mb-2 overflow-x-auto rounded-md bg-slate-900 p-3 text-xs text-slate-100 last:mb-0 [&>code]:bg-transparent [&>code]:p-0 [&>code]:text-inherit">
              {children}
            </pre>
          ),
          code: ({ children }) => (
            <code className="rounded bg-slate-200/70 px-1 py-0.5 font-mono text-xs text-slate-900">
              {children}
            </code>
          ),
          table: ({ children }) => (
            <div className="mb-2 overflow-x-auto last:mb-0">
              <table className="w-full border-collapse text-left text-xs sm:text-sm">
                {children}
              </table>
            </div>
          ),
          th: ({ children }) => (
            <th className="border border-slate-300 bg-slate-100 px-2.5 py-1.5 font-semibold text-slate-900">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="border border-slate-200 px-2.5 py-1.5 align-top">{children}</td>
          ),
          hr: () => <hr className="my-3 border-slate-200" />,
          a: ({ href, children }) => {
            if (href?.startsWith("#citation-")) {
              const label = href.slice("#citation-".length);
              const source = byLabel.get(label);
              if (source) {
                if (source.mime === PPTX_MIME) {
                  return (
                    <button
                      type="button"
                      onClick={() => onOpenPptx(source)}
                      title={`Open ${source.filename} Slide ${source.page_or_slide}`}
                      className="mx-0.5 inline-flex items-center rounded bg-primary/10 px-1 py-0.5 text-xs font-semibold text-primary hover:bg-primary/20"
                    >
                      {children}
                    </button>
                  );
                }
                return (
                  <a
                    href={pdfHref(source)}
                    target="_blank"
                    rel="noopener noreferrer"
                    title={`Open ${source.filename} page ${source.page_or_slide}`}
                    className="mx-0.5 inline-flex items-center rounded bg-primary/10 px-1 py-0.5 text-xs font-semibold text-primary hover:bg-primary/20"
                  >
                    {children}
                  </a>
                );
              }
            }
            return (
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className="text-primary underline underline-offset-2 hover:text-primary/80"
              >
                {children}
              </a>
            );
          },
        }}
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
}

export function AssistantClient() {
  const searchParams = useSearchParams();
  const initialCourseId = searchParams.get("course_id") ?? "";
  const initialMaterialId = searchParams.get("material_id") ?? "";

  const [courses, setCourses] = useState<Course[]>([]);
  const [coursesLoading, setCoursesLoading] = useState(true);
  const [selectedCourseId, setSelectedCourseId] = useState("");
  const [materials, setMaterials] = useState<Material[]>([]);
  const [materialsLoading, setMaterialsLoading] = useState(false);
  const [selectedMaterialId, setSelectedMaterialId] = useState("");

  const [quota, setQuota] = useState<ChatQuota | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [question, setQuestion] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeSlideSource, setActiveSlideSource] = useState<ChatSource | null>(
    null,
  );

  const courseSelectRef = useRef<HTMLSelectElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const appliedQueryScopeRef = useRef(false);

  useEffect(() => {
    let active = true;
    setCoursesLoading(true);

    Promise.all([coursesApi.list(), chatApi.quota().catch(() => null)])
      .then(([courseList, quotaInfo]) => {
        if (!active) return;
        setCourses(courseList);
        if (quotaInfo) {
          setQuota(quotaInfo);
        }

        if (courseList.length > 0) {
          const matchedCourse = courseList.find((c) => c.id === initialCourseId);
          setSelectedCourseId(matchedCourse ? matchedCourse.id : courseList[0].id);
        }
        setCoursesLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof ApiError
            ? err.detail
            : "Failed to load your courses.",
        );
        setCoursesLoading(false);
      });

    return () => {
      active = false;
    };
  }, [initialCourseId]);

  useEffect(() => {
    if (!selectedCourseId) {
      setMaterials([]);
      setSelectedMaterialId("");
      return;
    }

    let active = true;
    setMaterialsLoading(true);

    materialsApi
      .list(selectedCourseId)
      .then((list) => {
        if (!active) return;
        setMaterials(list);
        const indexedList = list.filter((m) => m.status === "indexed");

        if (
          !appliedQueryScopeRef.current &&
          initialMaterialId &&
          selectedCourseId === initialCourseId &&
          indexedList.some((m) => m.id === initialMaterialId)
        ) {
          setSelectedMaterialId(initialMaterialId);
        } else {
          setSelectedMaterialId("");
        }
        appliedQueryScopeRef.current = true;
        setMaterialsLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setMaterials([]);
        setSelectedMaterialId("");
        setMaterialsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [selectedCourseId, initialCourseId, initialMaterialId]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, submitting]);

  const indexedMaterials = useMemo(
    () => materials.filter((m) => m.status === "indexed"),
    [materials],
  );
  const processingCount = useMemo(
    () =>
      materials.filter(
        (m) =>
          m.status === "pending" ||
          m.status === "extracting" ||
          m.status === "embedding",
      ).length,
    [materials],
  );

  const selectedCourse = useMemo(
    () => courses.find((c) => c.id === selectedCourseId) ?? null,
    [courses, selectedCourseId],
  );
  const selectedMaterial = useMemo(
    () => indexedMaterials.find((m) => m.id === selectedMaterialId) ?? null,
    [indexedMaterials, selectedMaterialId],
  );

  const trimmedLength = question.trim().length;
  const isQuotaExhausted = quota !== null && quota.remaining <= 0;

  async function handleSubmit(event?: React.FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setError(null);

    if (!selectedCourseId) {
      setError("Please select a course first.");
      return;
    }

    const trimmed = question.trim();
    if (!trimmed) {
      setError("Please enter a question.");
      return;
    }
    if (trimmed.length > MAX_QUESTION_LEN) {
      setError("Question must be 2,000 characters or fewer.");
      return;
    }
    if (isQuotaExhausted) {
      setError("Daily limit reached, resets at midnight.");
      return;
    }

    const scopeLabel = selectedCourse
      ? selectedMaterial
        ? `${selectedCourse.name} · ${selectedMaterial.filename}`
        : `${selectedCourse.name} · All indexed files`
      : undefined;

    setSubmitting(true);
    try {
      const res = await chatApi.ask({
        course_id: selectedCourseId,
        material_id: selectedMaterialId || null,
        question: trimmed,
      });

      setQuota((prev) => ({
        limit: prev?.limit ?? Math.max(res.remaining_quota, 50),
        used: prev ? Math.max(0, prev.limit - res.remaining_quota) : 0,
        remaining: res.remaining_quota,
      }));

      const stamp = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setMessages((prev) => [
        ...prev,
        {
          id: `u-${stamp}`,
          role: "user",
          content: trimmed,
          scopeLabel,
        },
        {
          id: `a-${stamp}`,
          role: "assistant",
          content: res.answer,
          found: res.found,
          sources: res.sources,
        },
      ]);
      setQuestion("");
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) {
          setQuota((prev) =>
            prev
              ? { ...prev, used: prev.limit, remaining: 0 }
              : { limit: 50, used: 50, remaining: 0 },
          );
          setError(err.detail || "Daily limit reached, resets at midnight.");
        } else if (err.status === 502) {
          setError(
            err.detail ||
              "Could not get an answer right now. Please try again.",
          );
        } else {
          setError(err.detail);
        }
      } else {
        setError("Could not reach the server. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!submitting) {
        void handleSubmit();
      }
    }
  }

  const quotaBadgeVariant = !quota
    ? "outline"
    : quota.remaining === 0
      ? "destructive"
      : quota.remaining <= 5
        ? "warning"
        : "secondary";

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            AI Study Assistant
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Ask questions answered strictly from your uploaded lecture slides and
            notes, with page and slide citations.
          </p>
        </div>

        {quota ? (
          <Badge variant={quotaBadgeVariant} className="w-fit shrink-0 py-1 text-xs">
            {quota.remaining} / {quota.limit} requests left today
          </Badge>
        ) : null}
      </div>

      {coursesLoading ? (
        <Card>
          <CardContent className="p-6 text-sm text-muted-foreground">
            Loading your courses...
          </CardContent>
        </Card>
      ) : courses.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 p-10 text-center">
            <BookOpen className="h-10 w-10 text-slate-400" />
            <div>
              <h2 className="text-base font-medium text-slate-900">
                No courses yet
              </h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Create a course and upload PDF or PPTX materials before asking
                the AI Assistant.
              </p>
            </div>
            <Link
              href="/courses"
              className="mt-1 inline-flex h-10 items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
            >
              Go to Courses
            </Link>
          </CardContent>
        </Card>
      ) : (
        <>
          <Card>
            <CardContent className="grid grid-cols-1 gap-4 p-4 sm:grid-cols-2 sm:p-5">
              <div className="space-y-1.5">
                <Label htmlFor="assistant-course-select">Course scope</Label>
                <select
                  id="assistant-course-select"
                  ref={courseSelectRef}
                  value={selectedCourseId}
                  onChange={(e) => {
                    setSelectedCourseId(e.target.value);
                    setError(null);
                  }}
                  disabled={submitting}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {courses.map((course) => (
                    <option key={course.id} value={course.id}>
                      {course.code ? `${course.code} — ${course.name}` : course.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="assistant-material-select">
                  File filter (optional)
                </Label>
                <select
                  id="assistant-material-select"
                  value={selectedMaterialId}
                  onChange={(e) => setSelectedMaterialId(e.target.value)}
                  disabled={
                    submitting || materialsLoading || indexedMaterials.length === 0
                  }
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <option value="">
                    {materialsLoading
                      ? "Loading files..."
                      : `All indexed files (${indexedMaterials.length})`}
                  </option>
                  {indexedMaterials.map((mat) => (
                    <option key={mat.id} value={mat.id}>
                      {mat.filename}
                    </option>
                  ))}
                </select>
              </div>

              {!materialsLoading && indexedMaterials.length === 0 ? (
                <div className="sm:col-span-2">
                  <Alert className="flex flex-col gap-2 bg-slate-50 sm:flex-row sm:items-center sm:justify-between">
                    <span className="text-slate-700">
                      {processingCount > 0
                        ? `${processingCount} file(s) in this course are still being indexed.`
                        : "This course has no indexed files yet."}
                    </span>
                    <Link
                      href={`/courses/${encodeURIComponent(selectedCourseId)}/upload`}
                      className="inline-flex items-center gap-1.5 font-medium text-primary hover:underline"
                    >
                      <Upload className="h-3.5 w-3.5" />
                      Upload materials
                    </Link>
                  </Alert>
                </div>
              ) : null}
            </CardContent>
          </Card>

          <Card className="flex min-h-[340px] flex-col">
            <CardContent className="flex flex-1 flex-col gap-4 p-4 sm:p-5">
              {messages.length === 0 && !submitting ? (
                <div className="flex flex-1 flex-col items-center justify-center py-10 text-center">
                  <div className="flex h-11 w-11 items-center justify-center rounded-full bg-primary/10 text-primary">
                    <MessageSquare className="h-5 w-5" />
                  </div>
                  <h2 className="mt-3 text-base font-medium text-slate-900">
                    Ask a question about your slides
                  </h2>
                  <p className="mt-1 max-w-md text-sm text-muted-foreground">
                    Each question is answered on its own using only the materials
                    in the scope above. Out-of-scope questions won&apos;t use
                    your daily quota.
                  </p>
                </div>
              ) : (
                <div className="flex flex-col gap-4">
                  {messages.map((msg) =>
                    msg.role === "user" ? (
                      <div key={msg.id} className="flex flex-col items-end gap-1">
                        {msg.scopeLabel ? (
                          <span className="text-xs text-muted-foreground">
                            {msg.scopeLabel}
                          </span>
                        ) : null}
                        <div className="max-w-[88%] rounded-lg bg-primary px-4 py-2.5 text-sm text-primary-foreground sm:max-w-[78%]">
                          <p className="whitespace-pre-wrap">{msg.content}</p>
                        </div>
                      </div>
                    ) : (
                      <div key={msg.id} className="flex flex-col items-start gap-2">
                        <div
                          className={cn(
                            "w-full max-w-[95%] rounded-lg border px-4 py-3 sm:max-w-[88%]",
                            msg.found === false
                              ? "border-amber-200 bg-amber-50/70"
                              : "bg-slate-50",
                          )}
                        >
                          {msg.found === false ? (
                            <div className="space-y-2.5">
                              <div className="flex items-start gap-2 text-sm text-amber-900">
                                <SearchX className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                                <p>{msg.content}</p>
                              </div>
                              <div className="flex flex-wrap gap-2 pl-6">
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  onClick={() => courseSelectRef.current?.focus()}
                                >
                                  Choose another course
                                </Button>
                                {selectedCourseId ? (
                                  <Link
                                    href={`/courses/${encodeURIComponent(selectedCourseId)}/upload`}
                                    className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md border border-input bg-background px-3 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
                                  >
                                    <Upload className="h-3.5 w-3.5" />
                                    Upload material
                                  </Link>
                                ) : null}
                              </div>
                            </div>
                          ) : (
                            <div className="space-y-3">
                              {renderAnswerWithCitations(
                                msg.content,
                                msg.sources ?? [],
                                setActiveSlideSource,
                              )}

                              {msg.sources && msg.sources.length > 0 ? (
                                <div className="border-t pt-2.5">
                                  <p className="mb-1.5 text-xs font-medium text-muted-foreground">
                                    Sources
                                  </p>
                                  <div className="flex flex-wrap gap-2">
                                    {msg.sources.map((source) =>
                                      source.mime === PPTX_MIME ? (
                                        <button
                                          key={`${msg.id}-${source.label}`}
                                          type="button"
                                          onClick={() =>
                                            setActiveSlideSource(source)
                                          }
                                          className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:border-primary/40 hover:text-primary"
                                        >
                                          <FileText className="h-3 w-3 shrink-0" />
                                          <span className="max-w-[220px] truncate">
                                            {formatSourceChipLabel(source)}
                                          </span>
                                        </button>
                                      ) : (
                                        <a
                                          key={`${msg.id}-${source.label}`}
                                          href={pdfHref(source)}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:border-primary/40 hover:text-primary"
                                        >
                                          <ExternalLink className="h-3 w-3 shrink-0" />
                                          <span className="max-w-[220px] truncate">
                                            {formatSourceChipLabel(source)}
                                          </span>
                                        </a>
                                      ),
                                    )}
                                  </div>
                                </div>
                              ) : null}
                            </div>
                          )}
                        </div>
                      </div>
                    ),
                  )}

                  {submitting ? (
                    <div className="flex items-center gap-2 rounded-lg border bg-slate-50 px-4 py-3 text-sm text-muted-foreground sm:max-w-[60%]">
                      <Loader2 className="h-4 w-4 animate-spin text-primary" />
                      Searching your materials and drafting a cited answer...
                    </div>
                  ) : null}
                  <div ref={messagesEndRef} />
                </div>
              )}
            </CardContent>
          </Card>

          {error || isQuotaExhausted ? (
            <Alert variant="destructive" className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error ?? "Daily limit reached, resets at midnight."}</span>
            </Alert>
          ) : null}

          <form onSubmit={handleSubmit} className="space-y-2">
            <div className="rounded-lg border bg-white p-3 shadow-sm">
              <Label htmlFor="assistant-question" className="sr-only">
                Ask a question
              </Label>
              <textarea
                id="assistant-question"
                rows={3}
                value={question}
                onChange={(e) => {
                  setQuestion(e.target.value);
                  if (error) setError(null);
                }}
                onKeyDown={handleKeyDown}
                placeholder="Ask a question about the selected course or file..."
                disabled={submitting || isQuotaExhausted}
                className="w-full resize-none bg-transparent text-sm text-slate-900 placeholder:text-muted-foreground focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
              />
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t pt-2">
                <span
                  className={cn(
                    "text-xs",
                    trimmedLength > MAX_QUESTION_LEN
                      ? "font-medium text-destructive"
                      : "text-muted-foreground",
                  )}
                >
                  {trimmedLength} / {MAX_QUESTION_LEN} characters · Enter to send
                </span>

                <Button
                  type="submit"
                  disabled={submitting || isQuotaExhausted || !selectedCourseId}
                >
                  {submitting ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Send className="h-4 w-4" />
                  )}
                  {submitting ? "Sending..." : "Send"}
                </Button>
              </div>
            </div>
          </form>
        </>
      )}

      <SlideCitationModal
        source={activeSlideSource}
        onOpenChange={(open) => {
          if (!open) setActiveSlideSource(null);
        }}
      />
    </div>
  );
}
