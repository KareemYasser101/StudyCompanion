"use client";

import {
  Award,
  CalendarClock,
  FileCheck2,
  Layers,
  Loader2,
  Target,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, dashboardApi, type DashboardData } from "@/lib/api";

function formatDue(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function relativeDays(iso: string): string {
  const days = Math.floor((new Date(iso).getTime() - Date.now()) / 86_400_000);
  if (days <= 0) return "Today";
  if (days === 1) return "Tomorrow";
  return `In ${days} days`;
}

function practiseHref(topic: DashboardData["weak_topics"][number]): string {
  const params = new URLSearchParams({ course_id: topic.course_id, title: `Practice: ${topic.topic}` });
  if (topic.material_ids[0]) params.set("material_id", topic.material_ids[0]);
  return `/quizzes?${params.toString()}`;
}

function EmptyLine({ children }: { children: React.ReactNode }) {
  return <p className="text-sm text-muted-foreground">{children}</p>;
}

export default function DashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    dashboardApi
      .get()
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof ApiError ? err.detail : "Could not load your dashboard.");
      });
    return () => {
      active = false;
    };
  }, []);

  if (error) {
    return (
      <div className="mx-auto max-w-6xl">
        <Alert variant="destructive">{error}</Alert>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="mx-auto flex max-w-6xl items-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading your dashboard...
      </div>
    );
  }

  const { cards } = data;
  const summaryCards = [
    {
      label: "Flashcards due today",
      value: String(cards.flashcards_due_today),
      icon: Layers,
      href: "/flashcards",
    },
    {
      label: "Average quiz score",
      value: cards.average_quiz_score === null ? "—" : `${Math.round(cards.average_quiz_score)}%`,
      icon: Award,
      href: "/quizzes",
    },
    {
      label: "Next deadline",
      value: cards.next_deadline ? relativeDays(cards.next_deadline.due_at) : "None",
      hint: cards.next_deadline?.title,
      icon: CalendarClock,
      href: cards.next_deadline ? `/courses/${cards.next_deadline.course_id}` : "/courses",
    },
    {
      label: "Indexed materials",
      value: String(cards.indexed_materials),
      icon: FileCheck2,
      href: "/courses",
    },
  ];

  const nothingDue =
    data.due_today.flashcards.length === 0 && data.due_today.deadlines.length === 0;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Your deadlines, due flashcards, weak topics and recent quiz results in one place.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          return (
            <Link key={card.label} href={card.href} className="block">
              <Card className="h-full transition-colors hover:border-primary/40">
                <CardContent className="flex items-start gap-3 p-5">
                  <div className="rounded-md bg-primary/10 p-2 text-primary">
                    <Icon className="h-5 w-5" />
                  </div>
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-muted-foreground">{card.label}</p>
                    <p className="text-2xl font-semibold text-slate-900">{card.value}</p>
                    {card.hint ? (
                      <p className="truncate text-xs text-muted-foreground">{card.hint}</p>
                    ) : null}
                  </div>
                </CardContent>
              </Card>
            </Link>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Due today</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {nothingDue ? (
              <EmptyLine>Nothing due today. Nice work.</EmptyLine>
            ) : null}
            {data.due_today.flashcards.map((deck) => (
              <div key={deck.course_id} className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{deck.course_name}</p>
                  <p className="text-xs text-muted-foreground">{deck.due_count} flashcards due</p>
                </div>
                <Link
                  href={`/flashcards?course_id=${deck.course_id}`}
                  className={buttonVariants({ variant: "outline", size: "sm" })}
                >
                  Review
                </Link>
              </div>
            ))}
            {data.due_today.deadlines.map((d) => (
              <div key={d.id} className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{d.title}</p>
                  <p className="text-xs text-muted-foreground">
                    {d.course_name} · {formatDue(d.due_at)}
                  </p>
                </div>
                <Badge variant="destructive">{relativeDays(d.due_at)}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Upcoming deadlines (14 days)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.upcoming_deadlines.length === 0 ? (
              <EmptyLine>
                No deadlines in the next 14 days. Connect Canvas to import them automatically.
              </EmptyLine>
            ) : (
              data.upcoming_deadlines.map((d) => (
                <div key={d.id} className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{d.title}</p>
                    <p className="text-xs text-muted-foreground">
                      {d.course_name} · {d.kind} · {formatDue(d.due_at)}
                    </p>
                  </div>
                  <Badge variant="outline">{relativeDays(d.due_at)}</Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Target className="h-4 w-4" /> Weak topics
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.weak_topics.length === 0 ? (
              <EmptyLine>No weak topics yet. Topics under 60% in a quiz show up here.</EmptyLine>
            ) : (
              data.weak_topics.map((t) => (
                <div key={`${t.course_id}-${t.topic}`} className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{t.topic}</p>
                    <p className="text-xs text-muted-foreground">{t.course_name}</p>
                  </div>
                  <Link href={practiseHref(t)} className={buttonVariants({ size: "sm" })}>Practise</Link>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Recent quizzes</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {data.recent_quizzes.length === 0 ? (
              <EmptyLine>
                No quizzes taken yet. <Link href="/quizzes" className="text-primary underline">Generate one</Link>.
              </EmptyLine>
            ) : (
              data.recent_quizzes.map((q) => (
                <Link
                  key={q.attempt_id}
                  href={`/quizzes/${q.quiz_id}`}
                  className="flex items-center justify-between gap-3 rounded-md p-1 hover:bg-slate-50"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{q.quiz_title}</p>
                    <p className="text-xs text-muted-foreground">
                      {q.course_name} · {new Date(q.finished_at).toLocaleDateString()}
                    </p>
                  </div>
                  <Badge variant={q.score >= 60 ? "default" : "destructive"}>
                    {Math.round(q.score)}%
                  </Badge>
                </Link>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
