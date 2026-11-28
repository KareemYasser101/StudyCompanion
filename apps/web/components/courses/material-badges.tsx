import { Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";

export const NON_FINAL_STATUSES = new Set(["pending", "extracting", "embedding"]);

export function isNonFinalStatus(status: string): boolean {
  return NON_FINAL_STATUSES.has(status);
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  return `${(kb / 1024).toFixed(1)} MB`;
}

export function SourceBadge({ source }: { source: string }) {
  return (
    <Badge variant={source === "canvas" ? "secondary" : "outline"}>
      {source === "canvas" ? "Canvas" : "Upload"}
    </Badge>
  );
}

export function MaterialStatusBadge({ status }: { status: string }) {
  switch (status) {
    case "indexed":
      return <Badge variant="success">Indexed</Badge>;
    case "failed":
      return <Badge variant="destructive">Failed</Badge>;
    case "extracting":
      return (
        <Badge variant="warning" className="gap-1">
          <Loader2 className="h-3 w-3 animate-spin" />
          Extracting
        </Badge>
      );
    case "embedding":
      return (
        <Badge variant="warning" className="gap-1">
          <Loader2 className="h-3 w-3 animate-spin" />
          Embedding
        </Badge>
      );
    default:
      return (
        <Badge variant="secondary" className="gap-1">
          <Loader2 className="h-3 w-3 animate-spin" />
          Pending
        </Badge>
      );
  }
}
