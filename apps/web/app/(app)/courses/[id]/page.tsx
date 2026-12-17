"use client";

import {
  ArrowLeft,
  CalendarClock,
  ExternalLink,
  FileText,
  HelpCircle,
  Layers,
  MessageSquare,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  formatFileSize,
  isNonFinalStatus,
  MaterialStatusBadge,
  SourceBadge,
} from "@/components/courses/material-badges";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  ApiError,
  canvasApi,
  type CanvasStatus,
  type CourseDetail,
  coursesApi,
  type Material,
  materialsApi,
} from "@/lib/api";
import { cn } from "@/lib/utils";

type ActiveTab = "files" | "deadlines";

export default function CourseDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const courseId = params.id;

  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [materials, setMaterials] = useState<Material[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<ActiveTab>("files");

  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [deleteMaterialTarget, setDeleteMaterialTarget] =
    useState<Material | null>(null);
  const [deletingMaterial, setDeletingMaterial] = useState(false);

  const [deleteCourseOpen, setDeleteCourseOpen] = useState(false);
  const [deletingCourse, setDeletingCourse] = useState(false);
  const [canvasStatus, setCanvasStatus] = useState<CanvasStatus | null>(null);
  const [importingCanvas, setImportingCanvas] = useState(false);
  const [importNotice, setImportNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([
      coursesApi.get(courseId),
      canvasApi.status().catch(() => null),
    ])
      .then(([detail, cStatus]) => {
        if (active) {
          setCourse(detail);
          setMaterials(detail.materials);
          setCanvasStatus(cStatus);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof ApiError ? err.detail : "Failed to load course.",
          );
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [courseId]);

  async function handleImportFromCanvas() {
    setImportingCanvas(true);
    setError(null);
    setImportNotice(null);
    try {
      const updated = await canvasApi.importNow();
      setCanvasStatus(updated);
      setImportNotice("Canvas sync started. New files and deadlines will appear shortly.");
      window.setTimeout(async () => {
        try {
          const refreshed = await coursesApi.get(courseId);
          setCourse(refreshed);
          setMaterials(refreshed.materials);
        } catch {
          // ignore transient refresh failure
        }
      }, 2500);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Could not start Canvas import.",
      );
    } finally {
      setImportingCanvas(false);
    }
  }

  const hasNonFinal = materials.some((m) => isNonFinalStatus(m.status));

  useEffect(() => {
    if (!hasNonFinal) return;
    let active = true;
    const intervalId = window.setInterval(async () => {
      try {
        const updated = await materialsApi.list(courseId);
        if (active) {
          setMaterials(updated);
        }
      } catch {
        // Keep polling quietly on transient errors
      }
    }, 2000);

    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [courseId, hasNonFinal]);

  async function handleRetry(materialId: string) {
    setRetryingId(materialId);
    setError(null);
    try {
      const updated = await materialsApi.retry(materialId);
      setMaterials((prev) =>
        prev.map((m) => (m.id === materialId ? updated : m)),
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Could not retry material processing.",
      );
    } finally {
      setRetryingId(null);
    }
  }

  async function handleConfirmDeleteMaterial() {
    if (!deleteMaterialTarget) return;
    setDeletingMaterial(true);
    setError(null);
    try {
      await materialsApi.remove(deleteMaterialTarget.id);
      setMaterials((prev) =>
        prev.filter((m) => m.id !== deleteMaterialTarget.id),
      );
      setDeleteMaterialTarget(null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Could not delete material.",
      );
      setDeleteMaterialTarget(null);
    } finally {
      setDeletingMaterial(false);
    }
  }

  async function handleConfirmDeleteCourse() {
    if (!course) return;
    setDeletingCourse(true);
    setError(null);
    try {
      await coursesApi.remove(course.id);
      router.replace("/courses");
    } catch (err) {
      setError(
        err instanceof ApiError ? err.detail : "Could not delete course.",
      );
      setDeleteCourseOpen(false);
      setDeletingCourse(false);
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl space-y-6">
        <div className="h-5 w-32 animate-pulse rounded bg-slate-200" />
        <div className="h-24 animate-pulse rounded-lg border bg-white" />
        <div className="h-48 animate-pulse rounded-lg border bg-white" />
      </div>
    );
  }

  if (!course) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Link
          href="/courses"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Courses
        </Link>
        <Alert variant="destructive">{error ?? "Course not found."}</Alert>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <Link
          href="/courses"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Courses
        </Link>
      </div>

      <div className="flex flex-col gap-4 rounded-lg border bg-card p-6 shadow-sm sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="truncate text-2xl font-bold tracking-tight">
              {course.name}
            </h1>
            <Badge
              variant={course.source === "canvas" ? "secondary" : "outline"}
            >
              {course.source === "canvas" ? "Canvas" : "Manual"}
            </Badge>
          </div>
          {course.code ? (
            <p className="text-sm text-muted-foreground">{course.code}</p>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`/courses/${course.id}/upload`}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
          >
            <Upload className="h-4 w-4" />
            Upload Material
          </Link>
          <Link
            href={`/assistant?course_id=${encodeURIComponent(course.id)}`}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-md border border-input bg-background px-4 py-2 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
          >
            <MessageSquare className="h-4 w-4" />
            Ask AI
          </Link>
          {canvasStatus?.connected ? (
            <Button
              variant="outline"
              onClick={handleImportFromCanvas}
              disabled={importingCanvas || canvasStatus.import_status === "running"}
            >
              <RefreshCw className={cn("h-4 w-4", importingCanvas && "animate-spin")} />
              {importingCanvas ? "Importing..." : "Import from Canvas"}
            </Button>
          ) : null}
          {course.source === "manual" ? (
            <Button
              variant="outline"
              className="text-destructive hover:bg-destructive/10 hover:text-destructive"
              onClick={() => setDeleteCourseOpen(true)}
            >
              <Trash2 className="h-4 w-4" />
              Delete Course
            </Button>
          ) : null}
        </div>
      </div>

      {error ? <Alert variant="destructive">{error}</Alert> : null}
      {importNotice ? <Alert>{importNotice}</Alert> : null}

      <div className="border-b">
        <div className="flex gap-6" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "files"}
            onClick={() => setActiveTab("files")}
            className={cn(
              "border-b-2 pb-3 text-sm font-medium transition-colors",
              activeTab === "files"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            Files ({materials.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "deadlines"}
            onClick={() => setActiveTab("deadlines")}
            className={cn(
              "border-b-2 pb-3 text-sm font-medium transition-colors",
              activeTab === "deadlines"
                ? "border-primary text-primary"
                : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            Deadlines ({course.deadlines.length})
          </button>
        </div>
      </div>

      {activeTab === "files" ? (
        materials.length === 0 ? (
          <Card>
            <CardContent className="flex flex-col items-center justify-center py-12 text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
                <FileText className="h-6 w-6" />
              </div>
              <h2 className="text-base font-semibold">No materials yet</h2>
              <p className="mt-1 max-w-sm text-sm text-muted-foreground">
                Upload PDF or PPTX lecture files so StudyCompanion can index
                them for search and study tools.
              </p>
              <Link
                href={`/courses/${course.id}/upload`}
                className="mt-4 inline-flex h-10 items-center justify-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
              >
                <Upload className="h-4 w-4" />
                Upload Material
              </Link>
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-3">
            {materials.map((material) => {
              const isIndexed = material.status === "indexed";
              const isFailed = material.status === "failed";
              return (
                <Card key={material.id}>
                  <CardContent className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0 space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <FileText className="h-4 w-4 shrink-0 text-slate-500" />
                        {isIndexed ? (
                          <a
                            href={`/api/files/${material.id}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 truncate font-medium text-primary hover:underline"
                          >
                            <span className="truncate">{material.filename}</span>
                            <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                          </a>
                        ) : (
                          <span className="truncate font-medium text-slate-900">
                            {material.filename}
                          </span>
                        )}
                        <SourceBadge source={material.source} />
                        <MaterialStatusBadge status={material.status} />
                      </div>

                      <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                        <span>{formatFileSize(material.size_bytes)}</span>
                        <span>
                          Uploaded{" "}
                          {new Date(material.created_at).toLocaleDateString()}
                        </span>
                      </div>

                      {isFailed && material.error ? (
                        <p className="text-xs font-medium text-destructive">
                          {material.error}
                        </p>
                      ) : null}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {isIndexed ? (
                        <>
                          <Link
                            href={`/summaries?course_id=${encodeURIComponent(course.id)}&material_id=${encodeURIComponent(material.id)}`}
                            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md border border-input bg-background px-3 text-xs font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
                          >
                            <Sparkles className="h-3.5 w-3.5" />
                            Summarize
                          </Link>
                          <Link
                            href={`/quizzes?course_id=${encodeURIComponent(course.id)}&material_id=${encodeURIComponent(material.id)}`}
                            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md border border-input bg-background px-3 text-xs font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
                          >
                            <HelpCircle className="h-3.5 w-3.5" />
                            Quiz
                          </Link>
                          <Link
                            href={`/flashcards?course_id=${encodeURIComponent(course.id)}&material_id=${encodeURIComponent(material.id)}`}
                            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-md border border-input bg-background px-3 text-xs font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
                          >
                            <Layers className="h-3.5 w-3.5" />
                            Flashcards
                          </Link>
                        </>
                      ) : (
                        <>
                          <Button size="sm" variant="outline" disabled title="Wait for indexing to complete">
                            <Sparkles className="h-3.5 w-3.5" />
                            Summarize
                          </Button>
                          <Button size="sm" variant="outline" disabled title="Wait for indexing to complete">
                            <HelpCircle className="h-3.5 w-3.5" />
                            Quiz
                          </Button>
                          <Button size="sm" variant="outline" disabled title="Wait for indexing to complete">
                            <Layers className="h-3.5 w-3.5" />
                            Flashcards
                          </Button>
                        </>
                      )}

                      {isFailed ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => handleRetry(material.id)}
                          disabled={retryingId === material.id}
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                          {retryingId === material.id ? "Retrying..." : "Retry"}
                        </Button>
                      ) : null}

                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                        onClick={() => setDeleteMaterialTarget(material)}
                        aria-label={`Delete ${material.filename}`}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )
      ) : course.deadlines.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-600">
              <CalendarClock className="h-6 w-6" />
            </div>
            <h2 className="text-base font-semibold">
              {canvasStatus?.connected
                ? "No deadlines found for this course"
                : "Connect Canvas to see deadlines"}
            </h2>
            <p className="mt-1 max-w-sm text-sm text-muted-foreground">
              {canvasStatus?.connected
                ? "Assignments and quizzes with due dates in Canvas will appear here after importing."
                : "Assignment and quiz due dates are synced automatically once you connect your Canvas account."}
            </p>
            <Link
              href="/canvas"
              className="mt-4 inline-flex h-9 items-center justify-center rounded-md border border-input bg-background px-4 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
            >
              {canvasStatus?.connected ? "Manage Canvas Sync" : "Go to Canvas Connection"}
            </Link>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {course.deadlines.map((deadline) => {
            const dueDate = deadline.due_at ? new Date(deadline.due_at) : null;
            const isPast = dueDate ? dueDate.getTime() < Date.now() : false;
            return (
              <Card key={deadline.id}>
                <CardContent className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <CalendarClock className="h-4 w-4 shrink-0 text-primary" />
                      <span className="font-medium text-slate-900">
                        {deadline.title}
                      </span>
                      <Badge variant={deadline.kind === "quiz" ? "secondary" : "outline"}>
                        {deadline.kind === "quiz" ? "Quiz" : "Assignment"}
                      </Badge>
                    </div>
                  </div>
                  <div className="text-sm text-muted-foreground">
                    {dueDate ? (
                      <span className={cn(isPast && "text-destructive")}>
                        {isPast ? "Due (past): " : "Due: "}
                        {dueDate.toLocaleString(undefined, {
                          dateStyle: "medium",
                          timeStyle: "short",
                        })}
                      </span>
                    ) : (
                      <span>No due date set</span>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      <Dialog
        open={deleteMaterialTarget !== null}
        onOpenChange={(open) => {
          if (!open && !deletingMaterial) setDeleteMaterialTarget(null);
        }}
      >
        <DialogContent
          onClose={() => {
            if (!deletingMaterial) setDeleteMaterialTarget(null);
          }}
        >
          <DialogHeader>
            <DialogTitle>Delete material?</DialogTitle>
            <DialogDescription>
              This will permanently remove{" "}
              <span className="font-medium text-foreground">
                {deleteMaterialTarget?.filename}
              </span>{" "}
              and its indexed chunks.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setDeleteMaterialTarget(null)}
              disabled={deletingMaterial}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={handleConfirmDeleteMaterial}
              disabled={deletingMaterial}
            >
              {deletingMaterial ? "Deleting..." : "Delete"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={deleteCourseOpen}
        onOpenChange={(open) => {
          if (!open && !deletingCourse) setDeleteCourseOpen(false);
        }}
      >
        <DialogContent
          onClose={() => {
            if (!deletingCourse) setDeleteCourseOpen(false);
          }}
        >
          <DialogHeader>
            <DialogTitle>Delete course?</DialogTitle>
            <DialogDescription>
              This will permanently delete{" "}
              <span className="font-medium text-foreground">{course.name}</span>{" "}
              and all materials inside it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setDeleteCourseOpen(false)}
              disabled={deletingCourse}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={handleConfirmDeleteCourse}
              disabled={deletingCourse}
            >
              {deletingCourse ? "Deleting..." : "Delete course"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
