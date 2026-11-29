"use client";

import { Download, FileText } from "lucide-react";
import { useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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
  type ChatSource,
  type MaterialChunksResponse,
  materialsApi,
} from "@/lib/api";

interface SlideCitationModalProps {
  source: ChatSource | null;
  onOpenChange: (open: boolean) => void;
}

export function SlideCitationModal({
  source,
  onOpenChange,
}: SlideCitationModalProps) {
  const [data, setData] = useState<MaterialChunksResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!source) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }

    let active = true;
    setLoading(true);
    setError(null);
    setData(null);

    materialsApi
      .chunks(source.material_id, source.page_or_slide)
      .then((res) => {
        if (active) {
          setData(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof ApiError
              ? err.detail
              : "Could not load slide text. Please try again.",
          );
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [source]);

  return (
    <Dialog
      open={source !== null}
      onOpenChange={onOpenChange}
      maxWidthClassName="max-w-2xl"
    >
      <DialogContent onClose={() => onOpenChange(false)}>
        <DialogHeader className="pr-8">
          <DialogTitle className="flex items-center gap-2 text-base sm:text-lg">
            <FileText className="h-4 w-4 shrink-0 text-primary" />
            <span className="truncate">{source?.filename ?? "Slide"}</span>
          </DialogTitle>
          <DialogDescription>
            {source
              ? `[${source.label}] · Slide ${source.page_or_slide}`
              : "Slide content"}
          </DialogDescription>
        </DialogHeader>

        <div className="mt-4 max-h-[55vh] overflow-y-auto rounded-md border bg-slate-50 p-4">
          {loading ? (
            <p className="text-sm text-muted-foreground">
              Loading slide text...
            </p>
          ) : error ? (
            <Alert variant="destructive">{error}</Alert>
          ) : data && data.chunks.length > 0 ? (
            <div className="space-y-3 text-sm leading-relaxed text-slate-800">
              {data.chunks.map((chunk) => (
                <p key={chunk.id} className="whitespace-pre-wrap">
                  {chunk.content}
                </p>
              ))}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              No extracted text found for this slide.
            </p>
          )}
        </div>

        <DialogFooter className="sm:items-center sm:justify-between">
          {source ? (
            <a
              href={`/api/files/${encodeURIComponent(source.material_id)}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-2 rounded-md border border-input bg-background px-3 py-2 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
            >
              <Download className="h-4 w-4" />
              Download original file
            </a>
          ) : (
            <span />
          )}

          <Button
            type="button"
            variant="outline"
            onClick={() => onOpenChange(false)}
          >
            Close
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
