"use client";

import {
  ArrowLeft,
  CheckCircle2,
  FileText,
  Upload,
  UploadCloud,
  X,
} from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import {
  formatFileSize,
  isNonFinalStatus,
  MaterialStatusBadge,
} from "@/components/courses/material-badges";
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
import {
  ApiError,
  type CourseDetail,
  coursesApi,
  type Material,
  materialsApi,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const MAX_FILES = 10;

interface QueueItem {
  key: string;
  filename: string;
  outcome: "accepted" | "rejected" | "duplicate";
  materialId?: string;
  status?: string;
  reason?: string | null;
}

export default function UploadMaterialsPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const courseId = params.id;
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [loadingCourse, setLoadingCourse] = useState(true);
  const [pageError, setPageError] = useState<string | null>(null);

  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [queue, setQueue] = useState<QueueItem[]>([]);

  useEffect(() => {
    let active = true;
    coursesApi
      .get(courseId)
      .then((detail) => {
        if (active) {
          setCourse(detail);
          setLoadingCourse(false);
        }
      })
      .catch((err) => {
        if (active) {
          setPageError(
            err instanceof ApiError ? err.detail : "Failed to load course.",
          );
          setLoadingCourse(false);
        }
      });
    return () => {
      active = false;
    };
  }, [courseId]);

  const activeAcceptedIds = queue
    .filter(
      (item) =>
        item.outcome === "accepted" &&
        item.materialId &&
        isNonFinalStatus(item.status ?? "pending"),
    )
    .map((item) => item.materialId as string);

  useEffect(() => {
    if (activeAcceptedIds.length === 0) return;
    let active = true;
    const intervalId = window.setInterval(async () => {
      try {
        const latest = await materialsApi.list(courseId);
        if (!active) return;
        const byId = new Map<string, Material>(latest.map((m) => [m.id, m]));
        setQueue((prev) =>
          prev.map((item) => {
            if (!item.materialId) return item;
            const match = byId.get(item.materialId);
            if (!match) return item;
            return {
              ...item,
              status: match.status,
              reason: match.error,
            };
          }),
        );
      } catch {
        // Ignore transient poll errors
      }
    }, 2000);

    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [courseId, activeAcceptedIds.length]);

  function addFiles(incoming: FileList | File[]) {
    setPageError(null);
    const list = Array.from(incoming);
    if (list.length === 0) return;

    setSelectedFiles((prev) => {
      const combined = [...prev, ...list];
      if (combined.length > MAX_FILES) {
        setPageError(`You can upload at most ${MAX_FILES} files at a time.`);
        return combined.slice(0, MAX_FILES);
      }
      return combined;
    });
  }

  function removeSelectedFile(index: number) {
    setSelectedFiles((prev) => prev.filter((_, idx) => idx !== index));
  }

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    addFiles(event.dataTransfer.files);
  }

  async function handleUpload() {
    if (selectedFiles.length === 0) {
      setPageError("Please select at least one PDF or PPTX file.");
      return;
    }

    setPageError(null);
    setUploading(true);
    try {
      const response = await materialsApi.upload(courseId, selectedFiles);
      const newItems: QueueItem[] = response.results.map((res, idx) => ({
        key: `${Date.now()}-${idx}-${res.filename}`,
        filename: res.filename,
        outcome: res.status,
        materialId: res.material?.id,
        status: res.material?.status,
        reason: res.reason,
      }));
      setQueue((prev) => [...newItems, ...prev]);
      setSelectedFiles([]);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 413 || err.status === 415)) {
        const failedFile = selectedFiles[0];
        setQueue((prev) => [
          {
            key: `${Date.now()}-${failedFile?.name ?? "file"}`,
            filename: failedFile?.name ?? "Uploaded file",
            outcome: "rejected",
            reason: err.detail,
          },
          ...prev,
        ]);
        setSelectedFiles([]);
      } else {
        setPageError(
          err instanceof ApiError
            ? err.detail
            : "Upload failed. Please try again.",
        );
      }
    } finally {
      setUploading(false);
    }
  }

  if (loadingCourse) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="h-5 w-32 animate-pulse rounded bg-slate-200" />
        <div className="h-64 animate-pulse rounded-lg border bg-white" />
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
        <Alert variant="destructive">{pageError ?? "Course not found."}</Alert>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <Link
          href={`/courses/${course.id}`}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to {course.name}
        </Link>
      </div>

      <div>
        <h1 className="text-2xl font-bold tracking-tight">Upload Materials</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Course:{" "}
          <span className="font-medium text-foreground">
            {course.name}
            {course.code ? ` (${course.code})` : ""}
          </span>
        </p>
      </div>

      {pageError ? <Alert variant="destructive">{pageError}</Alert> : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Select PDF or PPTX files</CardTitle>
          <CardDescription>
            Up to {MAX_FILES} files per upload, maximum 50 MB per file.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            className={cn(
              "flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors",
              dragging
                ? "border-primary bg-primary/5"
                : "border-slate-300 bg-slate-50/70 hover:border-primary/60 hover:bg-slate-50",
            )}
          >
            <UploadCloud className="mb-3 h-10 w-10 text-primary" />
            <p className="text-sm font-medium text-slate-900">
              Drag and drop your PDF or PPTX files here
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              or click to browse from your computer
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="mt-4"
              onClick={(e) => {
                e.stopPropagation();
                fileInputRef.current?.click();
              }}
            >
              Browse files
            </Button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.pptx"
              multiple
              className="hidden"
              onChange={(e) => {
                if (e.target.files) {
                  addFiles(e.target.files);
                  e.target.value = "";
                }
              }}
            />
          </div>

          {selectedFiles.length > 0 ? (
            <div className="space-y-2">
              <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                Ready to upload ({selectedFiles.length}/{MAX_FILES})
              </p>
              <ul className="divide-y rounded-md border bg-white">
                {selectedFiles.map((file, idx) => (
                  <li
                    key={`${file.name}-${file.size}-${idx}`}
                    className="flex items-center justify-between gap-3 px-3 py-2.5 text-sm"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <FileText className="h-4 w-4 shrink-0 text-slate-500" />
                      <span className="truncate font-medium">{file.name}</span>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {formatFileSize(file.size)}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => removeSelectedFile(idx)}
                      className="rounded p-1 text-muted-foreground hover:bg-slate-100 hover:text-foreground"
                      aria-label={`Remove ${file.name}`}
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => router.push(`/courses/${course.id}`)}
              disabled={uploading}
            >
              Cancel
            </Button>
            <Button
              type="button"
              onClick={handleUpload}
              disabled={uploading || selectedFiles.length === 0}
            >
              <Upload className="h-4 w-4" />
              {uploading ? "Uploading..." : "Upload & Process"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {queue.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Processing queue</CardTitle>
            <CardDescription>
              Live extraction and embedding progress for your uploaded files.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {queue.map((item) => (
              <div
                key={item.key}
                className="flex flex-col gap-1.5 rounded-md border bg-white p-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 shrink-0 text-slate-500" />
                    <span className="truncate text-sm font-medium">
                      {item.filename}
                    </span>
                  </div>
                  {item.reason ? (
                    <p
                      className={cn(
                        "text-xs",
                        item.outcome === "rejected" || item.status === "failed"
                          ? "font-medium text-destructive"
                          : "text-muted-foreground",
                      )}
                    >
                      {item.reason}
                    </p>
                  ) : null}
                </div>

                <div className="shrink-0">
                  {item.outcome === "accepted" ? (
                    <MaterialStatusBadge status={item.status ?? "pending"} />
                  ) : item.outcome === "duplicate" ? (
                    <Badge variant="warning">Already uploaded</Badge>
                  ) : (
                    <Badge variant="destructive">Rejected</Badge>
                  )}
                </div>
              </div>
            ))}

            {activeAcceptedIds.length === 0 &&
            queue.some((item) => item.status === "indexed") ? (
              <div className="flex items-center justify-between rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
                <span className="inline-flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4" />
                  Processing complete.
                </span>
                <Link
                  href={`/courses/${course.id}`}
                  className="font-medium underline"
                >
                  View in Course Files
                </Link>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
