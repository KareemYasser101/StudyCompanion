"use client";

import {
  BookOpen,
  Download,
  FileText,
  Lightbulb,
  Loader2,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  ApiError,
  chatApi,
  type ChatQuota,
  type Course,
  coursesApi,
  type Material,
  materialsApi,
  summariesApi,
  type SummaryItem,
} from "@/lib/api";
import { cn } from "@/lib/utils";

export function SummariesClient() {
  const searchParams = useSearchParams();
  const initialCourseParam = searchParams.get("course_id") ?? "";
  const initialMaterialParam = searchParams.get("material_id") ?? "";

  const [courses, setCourses] = useState<Course[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<string>(initialCourseParam);
  const [materials, setMaterials] = useState<Material[]>([]);
  const [selectedMaterialId, setSelectedMaterialId] = useState<string>(initialMaterialParam);

  const [summaries, setSummaries] = useState<SummaryItem[]>([]);
  const [activeSummary, setActiveSummary] = useState<SummaryItem | null>(null);
  const [quota, setQuota] = useState<ChatQuota | null>(null);

  const [loadingInit, setLoadingInit] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      coursesApi.list(),
      summariesApi.list().catch(() => []),
      chatApi.quota().catch(() => null),
    ])
      .then(([courseList, summaryList, quotaData]) => {
        if (!active) return;
        setCourses(courseList);
        setSummaries(summaryList);
        setQuota(quotaData);
        if (!selectedCourseId && courseList.length > 0) {
          setSelectedCourseId(courseList[0].id);
        }
        if (initialMaterialParam) {
          const match = summaryList.find((s) => s.material_id === initialMaterialParam);
          if (match) setActiveSummary(match);
        } else if (summaryList.length > 0) {
          setActiveSummary(summaryList[0]);
        }
        setLoadingInit(false);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiError ? err.detail : "Could not load summaries.");
          setLoadingInit(false);
        }
      });
    return () => {
      active = false;
    };
  }, [selectedCourseId, initialMaterialParam]);

  useEffect(() => {
    if (!selectedCourseId) {
      setMaterials([]);
      return;
    }
    let active = true;
    materialsApi
      .list(selectedCourseId)
      .then((list) => {
        if (!active) return;
        const indexed = list.filter((m) => m.status === "indexed");
        setMaterials(indexed);
        setSelectedMaterialId((prev) => {
          if (prev && indexed.some((m) => m.id === prev)) return prev;
          return indexed[0]?.id ?? "";
        });
      })
      .catch(() => {
        if (active) setMaterials([]);
      });
    return () => {
      active = false;
    };
  }, [selectedCourseId]);

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedMaterialId) {
      setError("Please choose an indexed material to summarize.");
      return;
    }
    setGenerating(true);
    setError(null);
    try {
      const res = await summariesApi.generate(selectedMaterialId);
      setActiveSummary(res);
      setSummaries((prev) => {
        const exists = prev.some((s) => s.id === res.id);
        return exists ? prev.map((s) => (s.id === res.id ? res : s)) : [res, ...prev];
      });
      if (res.remaining_quota !== null) {
        setQuota((prev) =>
          prev
            ? {
                ...prev,
                remaining: res.remaining_quota!,
                used: prev.limit - res.remaining_quota!,
              }
            : null,
        );
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Could not generate summary right now. Please try again.",
      );
    } finally {
      setGenerating(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Lecture Summaries</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Generate structured, cached study summaries with slide ranges, definitions, and Markdown export.
          </p>
        </div>
        {quota ? (
          <Badge variant="outline" className="px-3 py-1 text-xs">
            Daily AI quota: {quota.remaining} / {quota.limit}
          </Badge>
        ) : null}
      </div>

      {error ? <Alert variant="destructive">{error}</Alert> : null}

      {loadingInit ? (
        <p className="text-sm text-muted-foreground">Loading summaries...</p>
      ) : courses.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center py-12 text-center">
            <FileText className="mb-3 h-8 w-8 text-primary" />
            <h2 className="text-base font-semibold">No courses yet</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Add a course and upload PDF or PPTX lecture files to generate summaries.
            </p>
            <Link href="/courses" className="mt-4">
              <Button variant="outline">Go to Courses</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left Panel: Generator + Saved Summaries */}
          <div className="space-y-4 lg:col-span-4">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Sparkles className="h-4 w-4 text-primary" />
                  Generate / Open Summary
                </CardTitle>
                <CardDescription>
                  Summaries are cached per file — reopening costs zero AI quota.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleGenerate} className="space-y-3">
                  <div className="space-y-1">
                    <Label htmlFor="sum-course">Course</Label>
                    <select
                      id="sum-course"
                      value={selectedCourseId}
                      onChange={(e) => {
                        setSelectedCourseId(e.target.value);
                        setSelectedMaterialId("");
                      }}
                      className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                    >
                      {courses.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-1">
                    <Label htmlFor="sum-mat">Indexed Lecture File</Label>
                    <select
                      id="sum-mat"
                      value={selectedMaterialId}
                      onChange={(e) => setSelectedMaterialId(e.target.value)}
                      disabled={materials.length === 0}
                      className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                    >
                      {materials.length === 0 ? (
                        <option value="">No indexed files in this course</option>
                      ) : (
                        materials.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.filename}
                          </option>
                        ))
                      )}
                    </select>
                  </div>

                  <Button
                    type="submit"
                    className="w-full"
                    disabled={generating || !selectedMaterialId}
                  >
                    {generating ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Summarizing...
                      </>
                    ) : (
                      "Generate / View Summary"
                    )}
                  </Button>
                </form>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-base">Saved Summaries ({summaries.length})</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {summaries.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    No summaries saved yet. Select a file above to create one.
                  </p>
                ) : (
                  summaries.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setActiveSummary(item)}
                      className={cn(
                        "flex w-full flex-col gap-0.5 rounded-md border p-2.5 text-left transition-colors",
                        activeSummary?.id === item.id
                          ? "border-primary bg-primary/5"
                          : "border-slate-200 bg-white hover:bg-slate-50",
                      )}
                    >
                      <span className="truncate text-sm font-medium text-slate-900">
                        {item.content.title}
                      </span>
                      <span className="truncate text-xs text-muted-foreground">
                        {item.filename}
                      </span>
                    </button>
                  ))
                )}
              </CardContent>
            </Card>
          </div>

          {/* Right Panel: Structured Summary Viewer */}
          <div className="lg:col-span-8">
            {activeSummary ? (
              <Card>
                <CardHeader className="border-b bg-slate-50/60">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <CardTitle className="text-xl">
                          {activeSummary.content.title}
                        </CardTitle>
                        {activeSummary.cached ? (
                          <Badge variant="secondary">Cached</Badge>
                        ) : null}
                      </div>
                      <CardDescription>
                        Source: {activeSummary.filename} · Generated{" "}
                        {new Date(activeSummary.created_at).toLocaleDateString()}
                      </CardDescription>
                    </div>
                    <a
                      href={summariesApi.exportUrl(activeSummary.id)}
                      download
                      className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-primary px-3.5 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
                    >
                      <Download className="h-4 w-4" />
                      Export (.md)
                    </a>
                  </div>
                </CardHeader>

                <CardContent className="space-y-6 pt-6">
                  <section className="space-y-2">
                    <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                      Overview
                    </h2>
                    <p className="text-sm leading-relaxed text-slate-800">
                      {activeSummary.content.overview}
                    </p>
                  </section>

                  {activeSummary.content.sections.length > 0 ? (
                    <section className="space-y-3">
                      <h2 className="flex items-center gap-1.5 text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        <BookOpen className="h-4 w-4" />
                        Key Sections
                      </h2>
                      <div className="space-y-3">
                        {activeSummary.content.sections.map((sec, idx) => (
                          <div
                            key={`${sec.heading}-${idx}`}
                            className="rounded-lg border bg-white p-4"
                          >
                            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                              <h3 className="font-semibold text-slate-900">
                                {sec.heading}
                              </h3>
                              {sec.slide_range ? (
                                <Badge variant="outline">{sec.slide_range}</Badge>
                              ) : null}
                            </div>
                            <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
                              {sec.key_points.map((pt, i) => (
                                <li key={i}>{pt}</li>
                              ))}
                            </ul>
                          </div>
                        ))}
                      </div>
                    </section>
                  ) : null}

                  {activeSummary.content.definitions.length > 0 ? (
                    <section className="space-y-3">
                      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        Key Definitions
                      </h2>
                      <div className="grid gap-3 sm:grid-cols-2">
                        {activeSummary.content.definitions.map((def, idx) => (
                          <div
                            key={`${def.term}-${idx}`}
                            className="rounded-lg border bg-slate-50 p-3.5"
                          >
                            <div className="mb-1 flex items-center justify-between gap-2">
                              <span className="text-sm font-semibold text-slate-900">
                                {def.term}
                              </span>
                              {def.slide_range ? (
                                <Badge variant="outline" className="text-[11px]">
                                  {def.slide_range}
                                </Badge>
                              ) : null}
                            </div>
                            <p className="text-xs leading-relaxed text-slate-700">
                              {def.definition}
                            </p>
                          </div>
                        ))}
                      </div>
                    </section>
                  ) : null}

                  {activeSummary.content.examples.length > 0 ? (
                    <section className="space-y-3">
                      <h2 className="flex items-center gap-1.5 text-sm font-semibold uppercase tracking-wide text-muted-foreground">
                        <Lightbulb className="h-4 w-4" />
                        Examples
                      </h2>
                      <div className="space-y-2.5">
                        {activeSummary.content.examples.map((ex, idx) => (
                          <div
                            key={`${ex.title}-${idx}`}
                            className="rounded-lg border border-amber-200/80 bg-amber-50/40 p-3.5"
                          >
                            <div className="mb-1 flex items-center justify-between gap-2">
                              <span className="text-sm font-semibold text-slate-900">
                                {ex.title}
                              </span>
                              {ex.slide_range ? (
                                <Badge variant="outline" className="text-[11px]">
                                  {ex.slide_range}
                                </Badge>
                              ) : null}
                            </div>
                            <p className="text-sm leading-relaxed text-slate-700">
                              {ex.description}
                            </p>
                          </div>
                        ))}
                      </div>
                    </section>
                  ) : null}
                </CardContent>
              </Card>
            ) : (
              <Card>
                <CardContent className="flex flex-col items-center py-16 text-center">
                  <FileText className="mb-3 h-10 w-10 text-muted-foreground" />
                  <h2 className="text-base font-semibold">Select a lecture file to summarize</h2>
                  <p className="mt-1 max-w-sm text-sm text-muted-foreground">
                    Choose a course and an indexed PDF or PPTX on the left to generate a structured
                    summary with slide ranges and Markdown export.
                  </p>
                </CardContent>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
