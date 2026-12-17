import { Suspense } from "react";

import { SummariesClient } from "@/components/summaries/summaries-client";

export default function SummariesPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl text-sm text-muted-foreground">
          Loading lecture summaries...
        </div>
      }
    >
      <SummariesClient />
    </Suspense>
  );
}
