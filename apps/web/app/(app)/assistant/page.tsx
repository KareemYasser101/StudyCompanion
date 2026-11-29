import { Suspense } from "react";

import { AssistantClient } from "@/components/assistant/assistant-client";

export default function AssistantPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-4xl py-8 text-sm text-muted-foreground">
          Loading AI Study Assistant...
        </div>
      }
    >
      <AssistantClient />
    </Suspense>
  );
}
