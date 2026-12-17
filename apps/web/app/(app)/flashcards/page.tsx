import { Suspense } from "react";

import { FlashcardsClient } from "@/components/flashcards/flashcards-client";

export default function FlashcardsPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-5xl text-sm text-muted-foreground">
          Loading flashcards...
        </div>
      }
    >
      <FlashcardsClient />
    </Suspense>
  );
}
