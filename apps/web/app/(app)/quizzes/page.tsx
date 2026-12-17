import { Suspense } from "react";

import { QuizzesClient } from "@/components/quizzes/quizzes-client";

export default function QuizzesPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-5xl text-sm text-muted-foreground">
          Loading practice quizzes...
        </div>
      }
    >
      <QuizzesClient />
    </Suspense>
  );
}
