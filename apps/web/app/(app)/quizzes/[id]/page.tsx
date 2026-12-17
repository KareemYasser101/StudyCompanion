import { Suspense } from "react";

import { QuizzesClient } from "@/components/quizzes/quizzes-client";

export default async function QuizDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-3xl text-sm text-muted-foreground">
          Loading quiz...
        </div>
      }
    >
      <QuizzesClient initialQuizId={id} />
    </Suspense>
  );
}
