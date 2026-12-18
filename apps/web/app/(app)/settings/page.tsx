"use client";

import { Link2, Loader2, LogOut, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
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
import { accountApi, ApiError, authApi, canvasApi, type SettingsData } from "@/lib/api";

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.detail : fallback;
}

export default function SettingsPage() {
  const router = useRouter();
  const [data, setData] = useState<SettingsData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [nameMsg, setNameMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [savingName, setSavingName] = useState(false);

  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [savingPw, setSavingPw] = useState(false);

  const [canvasMsg, setCanvasMsg] = useState<string | null>(null);
  const [disconnecting, setDisconnecting] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePw, setDeletePw] = useState("");
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let active = true;
    accountApi
      .get()
      .then((res) => {
        if (!active) return;
        setData(res);
        setName(res.user.full_name);
      })
      .catch((err) => {
        if (active) setLoadError(errorText(err, "Could not load your settings."));
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSaveName(event: FormEvent) {
    event.preventDefault();
    setSavingName(true);
    setNameMsg(null);
    try {
      const user = await accountApi.updateName(name);
      setData((prev) => (prev ? { ...prev, user } : prev));
      setName(user.full_name);
      setNameMsg({ ok: true, text: "Name updated." });
    } catch (err) {
      setNameMsg({ ok: false, text: errorText(err, "Could not update your name.") });
    } finally {
      setSavingName(false);
    }
  }

  async function handleChangePassword(event: FormEvent) {
    event.preventDefault();
    setSavingPw(true);
    setPwMsg(null);
    try {
      await accountApi.changePassword(currentPw, newPw, confirmPw);
      setCurrentPw("");
      setNewPw("");
      setConfirmPw("");
      setPwMsg({ ok: true, text: "Password updated." });
    } catch (err) {
      setPwMsg({ ok: false, text: errorText(err, "Could not change your password.") });
    } finally {
      setSavingPw(false);
    }
  }

  async function handleDisconnect() {
    setDisconnecting(true);
    setCanvasMsg(null);
    try {
      await canvasApi.disconnect();
      const status = await canvasApi.status();
      setData((prev) => (prev ? { ...prev, canvas: status } : prev));
      setCanvasMsg("Canvas disconnected. Imported courses and files were kept.");
    } catch (err) {
      setCanvasMsg(errorText(err, "Could not disconnect Canvas."));
    } finally {
      setDisconnecting(false);
    }
  }

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await authApi.logout();
    } finally {
      router.replace("/login");
    }
  }

  async function handleDelete(event: FormEvent) {
    event.preventDefault();
    setDeleting(true);
    setDeleteError(null);
    try {
      await accountApi.deleteAccount(deletePw);
      router.replace("/register");
    } catch (err) {
      setDeleteError(errorText(err, "Could not delete your account."));
      setDeleting(false);
    }
  }

  if (loadError) {
    return (
      <div className="mx-auto max-w-3xl">
        <Alert variant="destructive">{loadError}</Alert>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="mx-auto flex max-w-3xl items-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading settings...
      </div>
    );
  }

  const canvas = data.canvas;
  const canvasLinked = canvas.token_status !== null;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Manage your profile, password, Canvas connection and account.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Profile</CardTitle>
          <CardDescription>{data.user.email}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveName} className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="full_name">Full name</Label>
              <Input
                id="full_name"
                value={name}
                maxLength={100}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>
            {nameMsg ? (
              <Alert variant={nameMsg.ok ? "default" : "destructive"}>{nameMsg.text}</Alert>
            ) : null}
            <Button type="submit" disabled={savingName || name.trim() === data.user.full_name}>
              {savingName ? "Saving..." : "Save name"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Change password</CardTitle>
          <CardDescription>
            At least 8 characters with an uppercase letter, a lowercase letter and a digit.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleChangePassword} className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="current_password">Current password</Label>
              <Input
                id="current_password"
                type="password"
                autoComplete="current-password"
                value={currentPw}
                onChange={(e) => setCurrentPw(e.target.value)}
                required
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="new_password">New password</Label>
                <Input
                  id="new_password"
                  type="password"
                  autoComplete="new-password"
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="confirm_password">Confirm new password</Label>
                <Input
                  id="confirm_password"
                  type="password"
                  autoComplete="new-password"
                  value={confirmPw}
                  onChange={(e) => setConfirmPw(e.target.value)}
                  required
                />
              </div>
            </div>
            {pwMsg ? (
              <Alert variant={pwMsg.ok ? "default" : "destructive"}>{pwMsg.text}</Alert>
            ) : null}
            <Button type="submit" disabled={savingPw}>
              {savingPw ? "Updating..." : "Update password"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Link2 className="h-4 w-4" /> Canvas LMS
          </CardTitle>
          <CardDescription>
            {canvasLinked
              ? `Linked as ${canvas.canvas_name ?? "Canvas user"}.`
              : "Not connected. Connect Canvas to import courses, files and deadlines."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {canvasLinked ? (
            <div className="flex flex-wrap gap-2 text-sm">
              <Badge variant={canvas.token_status === "valid" ? "default" : "destructive"}>
                Token: {canvas.token_status}
              </Badge>
              <Badge variant="outline">Import: {canvas.import_status}</Badge>
              {canvas.last_import_at ? (
                <span className="text-muted-foreground">
                  Last import {new Date(canvas.last_import_at).toLocaleString()}
                </span>
              ) : null}
            </div>
          ) : null}
          {canvasMsg ? <Alert>{canvasMsg}</Alert> : null}
          <div className="flex flex-wrap gap-2">
            <Link href="/canvas" className={buttonVariants({ variant: "outline" })}>
              {canvasLinked ? "Manage Canvas" : "Connect Canvas"}
            </Link>
            {canvasLinked ? (
              <Button variant="outline" onClick={handleDisconnect} disabled={disconnecting}>
                {disconnecting ? "Disconnecting..." : "Disconnect"}
              </Button>
            ) : null}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Session</CardTitle>
        </CardHeader>
        <CardContent>
          <Button variant="outline" onClick={handleLogout} disabled={loggingOut}>
            <LogOut className="h-4 w-4" />
            {loggingOut ? "Logging out..." : "Log Out"}
          </Button>
        </CardContent>
      </Card>

      <Card className="border-destructive/40">
        <CardHeader>
          <CardTitle className="text-base text-destructive">Delete account</CardTitle>
          <CardDescription>
            Permanently deletes your account, courses, uploaded files, quizzes, flashcards,
            summaries and Canvas connection. This cannot be undone.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="destructive" onClick={() => setDeleteOpen(true)}>
            <Trash2 className="h-4 w-4" /> Delete my account
          </Button>
        </CardContent>
      </Card>

      <Dialog
        open={deleteOpen}
        onOpenChange={(open) => {
          if (!deleting) {
            setDeleteOpen(open);
            setDeletePw("");
            setDeleteError(null);
          }
        }}
      >
        <DialogContent>
          <form onSubmit={handleDelete} className="space-y-4">
            <DialogHeader>
              <DialogTitle>Delete your account?</DialogTitle>
              <DialogDescription>
                Enter your password to confirm. All of your data will be removed permanently.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-1.5">
              <Label htmlFor="delete_password">Password</Label>
              <Input
                id="delete_password"
                type="password"
                autoComplete="current-password"
                value={deletePw}
                onChange={(e) => setDeletePw(e.target.value)}
                required
                autoFocus
              />
            </div>
            {deleteError ? <Alert variant="destructive">{deleteError}</Alert> : null}
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setDeleteOpen(false)}
                disabled={deleting}
              >
                Cancel
              </Button>
              <Button type="submit" variant="destructive" disabled={deleting || !deletePw}>
                {deleting ? "Deleting..." : "Delete permanently"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
