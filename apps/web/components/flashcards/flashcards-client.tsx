"use client";

import {
  CheckCircle2,
  ExternalLink,
  FileText,
  Layers,
  Loader2,
  Pencil,
  RotateCw,
  Sparkles,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { SlideCitationModal } from "@/components/assistant/slide-citation-modal";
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
import {
  ApiError,
  chatApi,
  type ChatQuota,
  type ChatSource,
  type Course,
  coursesApi,
  type FlashcardDeckSummary,
  type FlashcardItem,
  type FlashcardRating,
  flashcardsApi,
  type Material,
  materialsApi,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const PPTX_MIME =
  "application/vnd.openxmlformats-officedocument.presentationml.presentation";

const RATINGS: Array<{
  value: FlashcardRating;
  label: string;
  hint: string;
  keyNum: string;
  className: string;
}> = [
  {
    value: "again",
    label: "Again",
    hint: "Same session",
    keyNum: "1",
    className: "border-red-300 bg-red-50 text-red-900 hover:bg-red-100",
  },
  {
    value: "hard",
    label: "Hard",
    hint: "Soon",
    keyNum: "2",
    className: "border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100",
  },
  {
    value: "good",
    label: "Good",
    hint: "Standard",
    keyNum: "3",
    className: "border-emerald-300 bg-emerald-50 text-emerald-900 hover:bg-emerald-100",
  },
  {
    value: "easy",
    label: "Easy",
    hint: "Several days",
    keyNum: "4",
    className: "border-sky-300 bg-sky-50 text-sky-900 hover:bg-sky-100",
  },
];

export function FlashcardsClient() {
  const searchParams = useSearchParams();
  const initialCourseParam = searchParams.get("course_id") ?? "";
  const initialMaterialParam = searchParams.get("material_id") ?? "";

  const [courses, setCourses] = useState<Course[]>([]);
  const [decks, setDecks] = useState<FlashcardDeckSummary[]>([]);
  const [selectedCourseId, setSelectedCourseId] = useState<string>(initialCourseParam);
  const [materials, setMaterials] = useState<Material[]>([]);
  const [selectedMaterialIds, setSelectedMaterialIds] = useState<string[]>(
    initialMaterialParam ? [initialMaterialParam] : [],
  );
  const [genCount, setGenCount] = useState<number>(15);
  const [genOpen, setGenOpen] = useState<boolean>(Boolean(initialMaterialParam));

  const [dueQueue, setDueQueue] = useState<FlashcardItem[]>([]);
  const [allCards, setAllCards] = useState<FlashcardItem[]>([]);
  const [activeTab, setActiveTab] = useState<"review" | "all">("review");
  const [flipped, setFlipped] = useState(false);

  const [quota, setQuota] = useState<ChatQuota | null>(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [editTarget, setEditTarget] = useState<FlashcardItem | null>(null);
  const [editFront, setEditFront] = useState("");
  const [editBack, setEditBack] = useState("");
  const [editTopic, setEditTopic] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  const [slideSource, setSlideSource] = useState<ChatSource | null>(null);

  const refreshDeckData = useCallback(async (courseId: string) => {
    const [deckList, dueList, fullList] = await Promise.all([
      flashcardsApi.decks().catch(() => []),
      courseId ? flashcardsApi.due(courseId).catch(() => []) : Promise.resolve([]),
      courseId ? flashcardsApi.list(courseId).catch(() => []) : Promise.resolve([]),
    ]);
    setDecks(deckList);
    setDueQueue(dueList);
    setAllCards(fullList);
    setFlipped(false);
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([
      coursesApi.list(),
      chatApi.quota().catch(() => null),
      flashcardsApi.decks().catch(() => []),
    ])
      .then(([courseList, quotaData, deckList]) => {
        if (!active) return;
        setCourses(courseList);
        setQuota(quotaData);
        setDecks(deckList);
        if (!selectedCourseId && courseList.length > 0) {
          setSelectedCourseId(courseList[0].id);
        }
        setLoading(false);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiError ? err.detail : "Could not load flashcard decks.");
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [selectedCourseId]);

  useEffect(() => {
    if (!selectedCourseId) return;
    let active = true;
    Promise.all([
      materialsApi.list(selectedCourseId).catch(() => []),
      refreshDeckData(selectedCourseId),
    ]).then(([matList]) => {
      if (!active) return;
      const indexed = matList.filter((m) => m.status === "indexed");
      setMaterials(indexed);
      setSelectedMaterialIds((prev) => {
        const valid = prev.filter((id) => indexed.some((m) => m.id === id));
        if (valid.length > 0) return valid;
        return indexed.map((m) => m.id);
      });
    });
    return () => {
      active = false;
    };
  }, [selectedCourseId, refreshDeckData]);

  const currentCard = dueQueue[0] ?? null;

  const handleRate = useCallback(
    async (rating: FlashcardRating) => {
      if (!currentCard || reviewing) return;
      setReviewing(true);
      setError(null);
      try {
        const updated = await flashcardsApi.review(currentCard.id, rating);
        setFlipped(false);
        setDueQueue((prev) => {
          const rest = prev.slice(1);
          // "Again" brings the card back later in the same session
          if (rating === "again") {
            return [...rest, updated];
          }
          return rest;
        });
        setAllCards((prev) =>
          prev.map((c) => (c.id === updated.id ? updated : c)),
        );
        const deckList = await flashcardsApi.decks().catch(() => null);
        if (deckList) setDecks(deckList);
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "Could not save review rating.");
      } finally {
        setReviewing(false);
      }
    },
    [currentCard, reviewing],
  );

  // Keyboard support: Space to flip, 1-4 to rate once flipped
  useEffect(() => {
    if (activeTab !== "review" || !currentCard || genOpen || editTarget) return;
    function onKeyDown(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "Space") {
        e.preventDefault();
        setFlipped((f) => !f);
      } else if (flipped) {
        if (e.key === "1") handleRate("again");
        else if (e.key === "2") handleRate("hard");
        else if (e.key === "3") handleRate("good");
        else if (e.key === "4") handleRate("easy");
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeTab, currentCard, flipped, genOpen, editTarget, handleRate]);

  async function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedCourseId || selectedMaterialIds.length === 0) {
      setError("Select at least one indexed material.");
      return;
    }
    setGenerating(true);
    setError(null);
    setNotice(null);
    try {
      const res = await flashcardsApi.generate({
        course_id: selectedCourseId,
        material_ids: selectedMaterialIds,
        count: genCount,
      });
      setQuota((prev) =>
        prev
          ? { ...prev, remaining: res.remaining_quota, used: prev.limit - res.remaining_quota }
          : null,
      );
      setNotice(
        res.skipped_duplicates > 0 && res.created_count > 0
          ? `${res.message} (${res.skipped_duplicates} duplicate${res.skipped_duplicates === 1 ? "" : "s"} skipped.)`
          : res.message,
      );
      setGenOpen(false);
      await refreshDeckData(selectedCourseId);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Could not generate flashcards right now.",
      );
    } finally {
      setGenerating(false);
    }
  }

  function openEdit(card: FlashcardItem) {
    setEditTarget(card);
    setEditFront(card.front);
    setEditBack(card.back);
    setEditTopic(card.topic);
  }

  async function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    if (!editTarget) return;
    setSavingEdit(true);
    setError(null);
    try {
      const updated = await flashcardsApi.update(editTarget.id, {
        front: editFront.trim(),
        back: editBack.trim(),
        topic: editTopic.trim(),
      });
      setDueQueue((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      setAllCards((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      setEditTarget(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not update flashcard.");
    } finally {
      setSavingEdit(false);
    }
  }

  async function handleDelete(cardId: string) {
    setError(null);
    try {
      await flashcardsApi.remove(cardId);
      setDueQueue((prev) => prev.filter((c) => c.id !== cardId));
      setAllCards((prev) => prev.filter((c) => c.id !== cardId));
      setFlipped(false);
      const deckList = await flashcardsApi.decks().catch(() => null);
      if (deckList) setDecks(deckList);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not delete flashcard.");
    }
  }

  function renderSourceBadge(source: ChatSource) {
    if (!source?.material_id) return null;
    const isPptx = source.mime === PPTX_MIME;
    const loc = isPptx ? `Slide ${source.page_or_slide}` : `p.${source.page_or_slide}`;
    if (isPptx) {
      return (
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setSlideSource(source);
          }}
          className="inline-flex items-center gap-1 rounded-md border bg-white px-2.5 py-1 text-xs font-medium text-primary hover:bg-primary/5"
        >
          <FileText className="h-3.5 w-3.5" />
          {source.filename} · {loc}
        </button>
      );
    }
    return (
      <a
        href={`/api/files/${encodeURIComponent(source.material_id)}#page=${source.page_or_slide}`}
        target="_blank"
        rel="noopener noreferrer"
        onClick={(e) => e.stopPropagation()}
        className="inline-flex items-center gap-1 rounded-md border bg-white px-2.5 py-1 text-xs font-medium text-primary hover:bg-primary/5"
      >
        <FileText className="h-3.5 w-3.5" />
        {source.filename} · {loc}
        <ExternalLink className="h-3 w-3" />
      </a>
    );
  }

  const activeDeck = decks.find((d) => d.course_id === selectedCourseId);

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Flashcards &amp; Spaced Repetition</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Review course decks with SM-2 scheduling. Click a card or press <kbd className="rounded border bg-slate-100 px-1.5 py-0.5 text-xs">Space</kbd> to flip.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {quota ? (
            <Badge variant="outline" className="px-3 py-1 text-xs">
              AI quota: {quota.remaining} / {quota.limit}
            </Badge>
          ) : null}
          <Button
            onClick={() => setGenOpen(true)}
            disabled={!selectedCourseId || materials.length === 0}
          >
            <Sparkles className="h-4 w-4" />
            Generate Flashcards
          </Button>
        </div>
      </div>

      {error ? <Alert variant="destructive">{error}</Alert> : null}
      {notice ? <Alert>{notice}</Alert> : null}

      {loading ? (
        <p className="text-sm text-muted-foreground">Loading decks...</p>
      ) : courses.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center py-12 text-center">
            <Layers className="mb-3 h-8 w-8 text-primary" />
            <h2 className="text-base font-semibold">No courses yet</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Add a course and upload lecture materials to generate flashcards.
            </p>
            <Link href="/courses" className="mt-4">
              <Button variant="outline">Go to Courses</Button>
            </Link>
          </CardContent>
        </Card>
      ) : (
        <>
          {/* Deck Selector Bar */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border bg-white p-4 shadow-sm">
            <div className="flex flex-wrap items-center gap-3">
              <Label htmlFor="fc-course" className="text-sm font-medium">
                Course Deck:
              </Label>
              <select
                id="fc-course"
                value={selectedCourseId}
                onChange={(e) => {
                  setSelectedCourseId(e.target.value);
                  setSelectedMaterialIds([]);
                }}
                className="h-9 rounded-md border border-input bg-background px-3 text-sm"
              >
                {courses.map((c) => {
                  const d = decks.find((x) => x.course_id === c.id);
                  return (
                    <option key={c.id} value={c.id}>
                      {c.name} ({d ? `${d.due_count} due / ${d.total_count} total` : "0 cards"})
                    </option>
                  );
                })}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant={activeTab === "review" ? "default" : "outline"}
                onClick={() => setActiveTab("review")}
              >
                Due Review ({dueQueue.length})
              </Button>
              <Button
                size="sm"
                variant={activeTab === "all" ? "default" : "outline"}
                onClick={() => setActiveTab("all")}
              >
                All Cards ({allCards.length})
              </Button>
            </div>
          </div>

          {activeTab === "review" ? (
            currentCard ? (
              <div className="mx-auto max-w-2xl space-y-4">
                <div className="flex items-center justify-between text-xs text-muted-foreground">
                  <span>
                    Deck: <strong className="text-foreground">{activeDeck?.course_name}</strong>
                  </span>
                  <span>
                    Remaining in session: <strong className="text-foreground">{dueQueue.length}</strong>
                  </span>
                </div>

                <Card
                  onClick={() => setFlipped((f) => !f)}
                  className="cursor-pointer select-none border-2 transition-shadow hover:shadow-md"
                >
                  <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                    <div className="flex items-center gap-2">
                      <Badge variant="secondary">{currentCard.topic}</Badge>
                      <Badge variant="outline">{flipped ? "Answer" : "Question"}</Badge>
                    </div>
                    <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => openEdit(currentCard)}
                        aria-label="Edit flashcard"
                      >
                        <Pencil className="h-4 w-4" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                        onClick={() => handleDelete(currentCard.id)}
                        aria-label="Delete flashcard"
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  </CardHeader>
                  <CardContent className="flex min-h-[220px] flex-col items-center justify-center px-8 py-10 text-center">
                    <p className="text-lg font-medium leading-relaxed text-slate-900">
                      {flipped ? currentCard.back : currentCard.front}
                    </p>
                    {flipped && currentCard.source ? (
                      <div className="mt-6">{renderSourceBadge(currentCard.source)}</div>
                    ) : null}
                  </CardContent>
                  <CardFooter className="justify-center border-t bg-slate-50/70 py-3 text-xs text-muted-foreground">
                    <RotateCw className="mr-1.5 h-3.5 w-3.5" />
                    {flipped ? "Rate how well you remembered (keys 1–4)" : "Click card or press Space to reveal answer"}
                  </CardFooter>
                </Card>

                {flipped ? (
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    {RATINGS.map((r) => (
                      <button
                        key={r.value}
                        type="button"
                        disabled={reviewing}
                        onClick={() => handleRate(r.value)}
                        className={cn(
                          "flex flex-col items-center rounded-lg border px-3 py-3 text-sm font-semibold transition-colors",
                          r.className,
                        )}
                      >
                        <span>
                          {r.label} <span className="text-xs opacity-60">({r.keyNum})</span>
                        </span>
                        <span className="mt-0.5 text-xs font-normal opacity-80">{r.hint}</span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="flex justify-center">
                    <Button onClick={() => setFlipped(true)}>Show Answer</Button>
                  </div>
                )}
              </div>
            ) : (
              <Card>
                <CardContent className="flex flex-col items-center py-14 text-center">
                  <CheckCircle2 className="mb-3 h-10 w-10 text-emerald-600" />
                  <h2 className="text-lg font-semibold">All caught up for this deck!</h2>
                  <p className="mt-1 max-w-md text-sm text-muted-foreground">
                    {allCards.length === 0
                      ? "No flashcards exist in this course yet. Generate flashcards from your indexed slides to start studying."
                      : `You have ${allCards.length} card${allCards.length === 1 ? "" : "s"} in this deck and none are due right now.`}
                  </p>
                  {materials.length > 0 ? (
                    <Button className="mt-4" onClick={() => setGenOpen(true)}>
                      <Sparkles className="h-4 w-4" />
                      Generate Flashcards
                    </Button>
                  ) : null}
                </CardContent>
              </Card>
            )
          ) : allCards.length === 0 ? (
            <Card>
              <CardContent className="py-10 text-center text-sm text-muted-foreground">
                No flashcards in this course deck yet.
              </CardContent>
            </Card>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {allCards.map((card) => (
                <Card key={card.id}>
                  <CardHeader className="pb-2">
                    <div className="flex items-start justify-between gap-2">
                      <Badge variant="secondary">{card.topic}</Badge>
                      <div className="flex items-center gap-1">
                        <Button size="sm" variant="ghost" onClick={() => openEdit(card)}>
                          <Pencil className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                          onClick={() => handleDelete(card.id)}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </div>
                    <CardTitle className="text-sm font-semibold">{card.front}</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2 text-sm text-muted-foreground">
                    <p>{card.back}</p>
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs">
                      <span>
                        Interval: {card.interval_days}d · Due{" "}
                        {new Date(card.due_at).toLocaleDateString()}
                      </span>
                      {card.source ? renderSourceBadge(card.source) : null}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      {/* Generate Flashcards Dialog */}
      <Dialog open={genOpen} onOpenChange={setGenOpen}>
        <DialogContent onClose={() => setGenOpen(false)}>
          <DialogHeader>
            <DialogTitle>Generate Flashcards</DialogTitle>
            <DialogDescription>
              Create 5–30 new flashcards into this course deck. Duplicate fronts are skipped automatically.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleGenerate} className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <Label>Indexed Materials</Label>
              <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-md border bg-slate-50 p-3">
                {materials.map((m) => (
                  <label key={m.id} className="flex cursor-pointer items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={selectedMaterialIds.includes(m.id)}
                      onChange={() =>
                        setSelectedMaterialIds((prev) =>
                          prev.includes(m.id)
                            ? prev.filter((x) => x !== m.id)
                            : [...prev, m.id],
                        )
                      }
                      className="h-4 w-4 rounded"
                    />
                    <span className="truncate">{m.filename}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="fc-count">Number of cards (5–30)</Label>
              <Input
                id="fc-count"
                type="number"
                min={5}
                max={30}
                value={genCount}
                onChange={(e) =>
                  setGenCount(Math.min(30, Math.max(5, Number(e.target.value) || 5)))
                }
              />
            </div>

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setGenOpen(false)}>
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={generating || selectedMaterialIds.length === 0}
              >
                {generating ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Generating...
                  </>
                ) : (
                  "Generate"
                )}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Edit Card Dialog */}
      <Dialog
        open={editTarget !== null}
        onOpenChange={(open) => {
          if (!open && !savingEdit) setEditTarget(null);
        }}
      >
        <DialogContent
          onClose={() => {
            if (!savingEdit) setEditTarget(null);
          }}
        >
          <DialogHeader>
            <DialogTitle>Edit Flashcard</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleSaveEdit} className="mt-4 space-y-3">
            <div className="space-y-1">
              <Label htmlFor="edit-topic">Topic</Label>
              <Input
                id="edit-topic"
                value={editTopic}
                onChange={(e) => setEditTopic(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="edit-front">Front</Label>
              <textarea
                id="edit-front"
                rows={3}
                value={editFront}
                onChange={(e) => setEditFront(e.target.value)}
                required
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="edit-back">Back</Label>
              <textarea
                id="edit-back"
                rows={4}
                value={editBack}
                onChange={(e) => setEditBack(e.target.value)}
                required
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setEditTarget(null)}
                disabled={savingEdit}
              >
                Cancel
              </Button>
              <Button type="submit" disabled={savingEdit}>
                {savingEdit ? "Saving..." : "Save Changes"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <SlideCitationModal
        source={slideSource}
        onOpenChange={(open) => {
          if (!open) setSlideSource(null);
        }}
      />
    </div>
  );
}
