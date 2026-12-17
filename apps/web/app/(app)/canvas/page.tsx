"use client";

import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Unlink,
} from "lucide-react";
import Link from "next/link";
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
import { ApiError, canvasApi, type CanvasStatus } from "@/lib/api";

function importBadgeVariant(status: string): "default" | "secondary" | "destructive" | "outline" {
  if (status === "complete") return "default";
  if (status === "failed") return "destructive";
  if (status === "running" || status === "partial") return "secondary";
  return "outline";
}

export default function CanvasPage() {
  const [status, setStatus] = useState<CanvasStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [importing, setImporting] = useState(false);
  const [disconnectOpen, setDisconnectOpen] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    canvasApi
      .status()
      .then((res) => {
        if (active) {
          setStatus(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiError ? err.detail : "Could not check Canvas status.");
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const isRunning = status?.import_status === "running";

  useEffect(() => {
    if (!isRunning) return;
    let active = true;
    const id = window.setInterval(async () => {
      try {
        const updated = await canvasApi.status();
        if (active) {
          setStatus(updated);
          if (updated.import_status === "complete") {
            setNotice("Canvas import completed! Your courses, lecture files, and deadlines are ready.");
          } else if (updated.import_status === "partial") {
            setNotice("Canvas import partially completed due to rate limits. You can run Import Now again.");
          }
        }
      } catch {
        // retry on next tick
      }
    }, 2000);
    return () => {
      active = false;
      window.clearInterval(id);
    };
  }, [isRunning]);

  async function handleConnect(e: React.FormEvent) {
    e.preventDefault();
    if (!token.trim()) {
      setError("Please paste your Canvas personal access token.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await canvasApi.connect(token.trim());
      setToken("");
      setNotice(res.message);
      const updated = await canvasApi.status();
      setStatus(updated);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Could not validate your Canvas token. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleImportNow() {
    setImporting(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await canvasApi.importNow();
      setStatus(updated);
      setNotice("Import started. We are syncing your Canvas courses, files, and deadlines.");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not start Canvas import.");
    } finally {
      setImporting(false);
    }
  }

  async function handleDisconnect() {
    setDisconnecting(true);
    setError(null);
    setNotice(null);
    try {
      await canvasApi.disconnect();
      setStatus({
        connected: false,
        token_status: null,
        import_status: "idle",
        canvas_name: null,
        last_import_at: null,
      });
      setDisconnectOpen(false);
      setNotice("Canvas disconnected. Previously imported courses and files were kept.");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not disconnect Canvas.");
      setDisconnectOpen(false);
    } finally {
      setDisconnecting(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Canvas LMS Connection</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Sync your EUI courses, PDF/PPTX lecture slides, and upcoming assignment &amp; quiz deadlines.
          </p>
        </div>
        <Link href="/courses">
          <Button variant="outline">Skip for now</Button>
        </Link>
      </div>

      {error ? <Alert variant="destructive">{error}</Alert> : null}
      {notice ? <Alert>{notice}</Alert> : null}

      {status?.token_status === "invalid" ? (
        <Alert variant="destructive" className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            Your saved Canvas token was rejected or expired. Generate a fresh access token in Canvas
            and paste it below to reconnect.
          </div>
        </Alert>
      ) : null}

      {loading ? (
        <Card>
          <CardContent className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            Checking Canvas connection status...
          </CardContent>
        </Card>
      ) : status?.connected ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                <CardTitle className="text-lg">Connected to Canvas</CardTitle>
              </div>
              <Badge variant={importBadgeVariant(status.import_status)}>
                Import: {status.import_status}
              </Badge>
            </div>
            <CardDescription>
              Signed in as <span className="font-medium text-foreground">{status.canvas_name}</span>.
              Your personal access token is encrypted at rest and never exposed.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border bg-slate-50 px-4 py-3">
              <span className="text-muted-foreground">Last successful sync</span>
              <span className="font-medium text-slate-900">
                {status.last_import_at
                  ? new Date(status.last_import_at).toLocaleString()
                  : status.import_status === "running"
                    ? "Syncing now..."
                    : "Not yet completed"}
              </span>
            </div>
            {status.import_status === "running" ? (
              <p className="flex items-center gap-2 text-xs text-muted-foreground">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Importing courses, deadlines, and indexing PDF/PPTX materials in the background...
              </p>
            ) : null}
          </CardContent>
          <CardFooter className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <Button
                onClick={handleImportNow}
                disabled={importing || status.import_status === "running"}
              >
                <RefreshCw className={`h-4 w-4 ${importing || isRunning ? "animate-spin" : ""}`} />
                {isRunning ? "Importing..." : "Import Now"}
              </Button>
              <Link href="/courses">
                <Button variant="outline">View Courses</Button>
              </Link>
            </div>
            <Button
              variant="outline"
              className="text-destructive hover:bg-destructive/10 hover:text-destructive"
              onClick={() => setDisconnectOpen(true)}
            >
              <Unlink className="h-4 w-4" />
              Disconnect
            </Button>
          </CardFooter>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <KeyRound className="h-5 w-5 text-primary" />
            {status?.connected ? "Replace Canvas Access Token" : "Connect with Personal Access Token"}
          </CardTitle>
          <CardDescription>
            Follow these steps in EUI Canvas to create a read-only personal access token:
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <ol className="list-decimal space-y-1.5 pl-5 text-sm text-muted-foreground">
            <li>Log in to EUI Canvas and click <strong className="text-foreground">Account → Settings</strong> in the left sidebar.</li>
            <li>Scroll to <strong className="text-foreground">Approved Integrations</strong> and click <strong className="text-foreground">+ New Access Token</strong>.</li>
            <li>Enter purpose <strong className="text-foreground">StudyCompanion</strong>, generate the token, and copy it immediately.</li>
            <li>Paste the token below and click <strong className="text-foreground">Validate &amp; Connect</strong>.</li>
          </ol>

          <form onSubmit={handleConnect} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="canvas-token">Canvas Personal Access Token</Label>
              <Input
                id="canvas-token"
                type="password"
                autoComplete="off"
                placeholder="Paste your Canvas access token here"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                disabled={submitting}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <ShieldCheck className="h-4 w-4 text-emerald-600" />
                Encrypted with Fernet before storage; read-only Canvas API requests.
              </p>
              <Button type="submit" disabled={submitting || !token.trim()}>
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Validating...
                  </>
                ) : (
                  "Validate & Connect"
                )}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Dialog
        open={disconnectOpen}
        onOpenChange={(open) => {
          if (!open && !disconnecting) setDisconnectOpen(false);
        }}
      >
        <DialogContent
          onClose={() => {
            if (!disconnecting) setDisconnectOpen(false);
          }}
        >
          <DialogHeader>
            <DialogTitle>Disconnect Canvas?</DialogTitle>
            <DialogDescription>
              This deletes your saved Canvas token and stops future imports. Courses and materials
              already imported will remain in your workspace.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setDisconnectOpen(false)}
              disabled={disconnecting}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={handleDisconnect}
              disabled={disconnecting}
            >
              {disconnecting ? "Disconnecting..." : "Disconnect"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
