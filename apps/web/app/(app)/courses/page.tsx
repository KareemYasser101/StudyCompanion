"use client";

import { BookOpen, FolderOpen, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, type Course, coursesApi } from "@/lib/api";

export default function CoursesPage() {
  const router = useRouter();
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(true);
  const [pageError, setPageError] = useState<string | null>(null);

  const [addOpen, setAddOpen] = useState(false);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<Course | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let active = true;
    coursesApi
      .list()
      .then((data) => {
        if (active) {
          setCourses(data);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setPageError(
            err instanceof ApiError ? err.detail : "Failed to load courses.",
          );
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  function openAddDialog() {
    setName("");
    setCode("");
    setFormError(null);
    setAddOpen(true);
  }

  async function handleCreateCourse(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);

    const trimmedName = name.trim();
    const trimmedCode = code.trim();
    if (!trimmedName) {
      setFormError("Course name is required.");
      return;
    }
    if (trimmedName.length > 100) {
      setFormError("Course name must be 100 characters or fewer.");
      return;
    }
    if (trimmedCode.length > 64) {
      setFormError("Course code must be 64 characters or fewer.");
      return;
    }

    setCreating(true);
    try {
      const created = await coursesApi.create({
        name: trimmedName,
        code: trimmedCode || null,
      });
      setAddOpen(false);
      router.push(`/courses/${created.id}`);
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.detail : "Could not create course.",
      );
    } finally {
      setCreating(false);
    }
  }

  async function handleConfirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    setPageError(null);
    try {
      await coursesApi.remove(deleteTarget.id);
      setCourses((prev) => prev.filter((item) => item.id !== deleteTarget.id));
      setDeleteTarget(null);
    } catch (err) {
      setPageError(
        err instanceof ApiError ? err.detail : "Could not delete course.",
      );
      setDeleteTarget(null);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Courses</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Browse your courses, upload lecture slides, and manage study files.
          </p>
        </div>
        <Button onClick={openAddDialog}>
          <Plus className="h-4 w-4" />
          Add course
        </Button>
      </div>

      {pageError ? <Alert variant="destructive">{pageError}</Alert> : null}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((n) => (
            <Card key={n} className="animate-pulse">
              <CardHeader className="space-y-2">
                <div className="h-5 w-2/3 rounded bg-slate-200" />
                <div className="h-4 w-1/3 rounded bg-slate-100" />
              </CardHeader>
              <CardContent>
                <div className="h-4 w-1/2 rounded bg-slate-100" />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : courses.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
              <BookOpen className="h-6 w-6" />
            </div>
            <h2 className="text-base font-semibold">No courses yet</h2>
            <p className="mt-1 max-w-sm text-sm text-muted-foreground">
              Add a manual course to start uploading PDF or PPTX lecture
              materials.
            </p>
            <Button className="mt-4" onClick={openAddDialog}>
              <Plus className="h-4 w-4" />
              Add course
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {courses.map((course) => (
            <Card key={course.id} className="flex flex-col justify-between">
              <CardHeader className="pb-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <CardTitle className="truncate text-lg">
                      <Link
                        href={`/courses/${course.id}`}
                        className="hover:text-primary hover:underline"
                      >
                        {course.name}
                      </Link>
                    </CardTitle>
                    {course.code ? (
                      <CardDescription className="mt-1 truncate">
                        {course.code}
                      </CardDescription>
                    ) : null}
                  </div>
                  <Badge
                    variant={
                      course.source === "canvas" ? "secondary" : "outline"
                    }
                  >
                    {course.source === "canvas" ? "Canvas" : "Manual"}
                  </Badge>
                </div>
              </CardHeader>

              <CardContent className="pb-4 text-sm text-muted-foreground">
                {course.file_count}{" "}
                {course.file_count === 1 ? "material" : "materials"}
              </CardContent>

              <CardFooter className="flex items-center justify-between gap-2 border-t pt-4">
                <Link
                  href={`/courses/${course.id}`}
                  className="inline-flex h-9 items-center justify-center gap-2 rounded-md border border-input bg-background px-3 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
                >
                  <FolderOpen className="h-4 w-4" />
                  Open
                </Link>
                {course.source === "manual" ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                    onClick={() => setDeleteTarget(course)}
                  >
                    <Trash2 className="h-4 w-4" />
                    Delete
                  </Button>
                ) : null}
              </CardFooter>
            </Card>
          ))}
        </div>
      )}

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent onClose={() => setAddOpen(false)}>
          <DialogHeader>
            <DialogTitle>Add course</DialogTitle>
            <DialogDescription>
              Create a manual course so you can upload and organize lecture
              materials.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateCourse} noValidate className="mt-4 space-y-4">
            {formError ? <Alert variant="destructive">{formError}</Alert> : null}
            <div className="space-y-2">
              <Label htmlFor="course-name">Course name</Label>
              <Input
                id="course-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Operating Systems"
                maxLength={100}
                required
                autoFocus
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="course-code">Course code (optional)</Label>
              <Input
                id="course-code"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="e.g. CSE 321"
                maxLength={64}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setAddOpen(false)}
                disabled={creating}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={creating}>
                {creating ? "Creating..." : "Create course"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open && !deleting) setDeleteTarget(null);
        }}
      >
        <DialogContent
          onClose={() => {
            if (!deleting) setDeleteTarget(null);
          }}
        >
          <DialogHeader>
            <DialogTitle>Delete course?</DialogTitle>
            <DialogDescription>
              This will permanently delete{" "}
              <span className="font-medium text-foreground">
                {deleteTarget?.name}
              </span>{" "}
              and all uploaded materials and indexed chunks inside it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setDeleteTarget(null)}
              disabled={deleting}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={handleConfirmDelete}
              disabled={deleting}
            >
              {deleting ? "Deleting..." : "Delete course"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
