export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export interface ApiFetchOptions extends RequestInit {
  redirectOn401?: boolean;
}

export async function apiFetch<T>(
  path: string,
  options: ApiFetchOptions = {},
): Promise<T> {
  const { redirectOn401 = true, headers, body, ...rest } = options;
  const resolvedHeaders = new Headers(headers);
  if (body && !(body instanceof FormData) && !resolvedHeaders.has("Content-Type")) {
    resolvedHeaders.set("Content-Type", "application/json");
  }

  const response = await fetch(`/api${path}`, {
    ...rest,
    body,
    headers: resolvedHeaders,
    credentials: "include",
  });

  if (response.status === 401) {
    let detail = "Authentication required.";
    try {
      const data = (await response.json()) as { detail?: string };
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore non-JSON body
    }
    if (
      redirectOn401 &&
      typeof window !== "undefined" &&
      !window.location.pathname.startsWith("/login") &&
      !window.location.pathname.startsWith("/register")
    ) {
      window.location.assign("/login");
    }
    throw new ApiError(401, detail);
  }

  if (!response.ok) {
    let detail = "Something went wrong. Please try again.";
    try {
      const data = (await response.json()) as { detail?: string };
      if (data?.detail) detail = data.detail;
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export interface User {
  id: string;
  full_name: string;
  email: string;
  created_at: string;
}

export interface CanvasStatus {
  connected: boolean;
  token_status: string | null;
  import_status: string;
  canvas_name: string | null;
  last_import_at: string | null;
}

export interface RegisterInput {
  full_name: string;
  email: string;
  password: string;
  password_confirm: string;
}

export interface LoginInput {
  email: string;
  password: string;
}

export const authApi = {
  register: (data: RegisterInput) =>
    apiFetch<User>("/auth/register", {
      method: "POST",
      body: JSON.stringify(data),
      redirectOn401: false,
    }),
  login: (data: LoginInput) =>
    apiFetch<User>("/auth/login", {
      method: "POST",
      body: JSON.stringify(data),
      redirectOn401: false,
    }),
  logout: () =>
    apiFetch<{ detail: string }>("/auth/logout", {
      method: "POST",
      redirectOn401: false,
    }),
  me: (redirectOn401 = true) =>
    apiFetch<User>("/auth/me", {
      method: "GET",
      redirectOn401,
    }),
};

export interface CanvasConnectResponse {
  canvas_name: string;
  course_count: number;
  import_status: string;
  message: string;
}

export const canvasApi = {
  connect: (token: string) =>
    apiFetch<CanvasConnectResponse>("/canvas/token", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),
  importNow: () =>
    apiFetch<CanvasStatus>("/canvas/import", {
      method: "POST",
    }),
  status: () =>
    apiFetch<CanvasStatus>("/canvas/status", {
      method: "GET",
    }),
  disconnect: () =>
    apiFetch<{ detail: string }>("/canvas/token", {
      method: "DELETE",
    }),
};

export interface Course {
  id: string;
  source: "manual" | "canvas" | string;
  canvas_id: string | null;
  name: string;
  code: string | null;
  file_count: number;
}

export interface Material {
  id: string;
  course_id: string;
  source: "upload" | "canvas" | string;
  filename: string;
  mime: string;
  size_bytes: number;
  status: "pending" | "extracting" | "embedding" | "indexed" | "failed" | string;
  error: string | null;
  created_at: string;
}

export interface CourseDetail extends Course {
  materials: Material[];
  deadlines: Array<{
    id: string;
    kind: string;
    title: string;
    due_at: string | null;
  }>;
}

export interface CreateCourseInput {
  name: string;
  code?: string | null;
}

export interface UploadFileResult {
  filename: string;
  status: "accepted" | "rejected" | "duplicate";
  status_code: number | null;
  reason: string | null;
  material: Material | null;
}

export interface UploadMaterialsResponse {
  results: UploadFileResult[];
}

export interface MaterialChunk {
  id: string;
  page_or_slide: number;
  content: string;
}

export interface MaterialChunksResponse {
  material_id: string;
  filename: string;
  mime: string;
  page: number;
  chunks: MaterialChunk[];
}

export const coursesApi = {
  list: () =>
    apiFetch<Course[]>("/courses", {
      method: "GET",
    }),
  create: (data: CreateCourseInput) =>
    apiFetch<Course>("/courses", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  get: (courseId: string) =>
    apiFetch<CourseDetail>(`/courses/${courseId}`, {
      method: "GET",
    }),
  remove: (courseId: string) =>
    apiFetch<{ detail: string }>(`/courses/${courseId}`, {
      method: "DELETE",
    }),
};

export const materialsApi = {
  list: (courseId: string) =>
    apiFetch<Material[]>(`/materials?course_id=${encodeURIComponent(courseId)}`, {
      method: "GET",
    }),
  upload: (courseId: string, files: File[]) => {
    const formData = new FormData();
    formData.append("course_id", courseId);
    for (const file of files) {
      formData.append("files", file);
    }
    return apiFetch<UploadMaterialsResponse>("/materials", {
      method: "POST",
      body: formData,
    });
  },
  remove: (materialId: string) =>
    apiFetch<{ detail: string }>(`/materials/${materialId}`, {
      method: "DELETE",
    }),
  retry: (materialId: string) =>
    apiFetch<Material>(`/materials/${materialId}/retry`, {
      method: "POST",
    }),
  chunks: (materialId: string, page: number) =>
    apiFetch<MaterialChunksResponse>(
      `/materials/${materialId}/chunks?page=${page}`,
      {
        method: "GET",
      },
    ),
};

export interface ChatSource {
  label: string;
  material_id: string;
  filename: string;
  mime: string;
  page_or_slide: number;
}

export interface ChatRequestInput {
  course_id: string;
  material_id?: string | null;
  question: string;
}

export interface ChatResponse {
  found: boolean;
  answer: string;
  sources: ChatSource[];
  remaining_quota: number;
}

export interface ChatQuota {
  limit: number;
  used: number;
  remaining: number;
}

export const chatApi = {
  quota: () =>
    apiFetch<ChatQuota>("/chat/quota", {
      method: "GET",
    }),
  ask: (data: ChatRequestInput) =>
    apiFetch<ChatResponse>("/chat", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

// ---- P3: Practice Quizzes ----

export interface QuizQuestionPublic {
  id: string;
  position: number;
  type: "mcq" | "tf" | string;
  question: string;
  options: string[];
  topic: string;
}

export interface QuizAttemptSummary {
  id: string;
  quiz_id: string;
  score: number | null;
  weak_topics: string[] | null;
  started_at: string;
  finished_at: string | null;
}

export interface QuizListItem {
  id: string;
  course_id: string;
  title: string;
  difficulty: string;
  question_count: number;
  latest_score: number | null;
  created_at: string;
}

export interface QuizGenerateInput {
  course_id: string;
  material_ids?: string[];
  num_questions?: number;
  question_type?: "mcq" | "tf" | "mixed";
  difficulty?: "easy" | "medium" | "hard";
  title?: string;
}

export interface QuizGenerateResponse {
  quiz_id: string;
  attempt_id: string;
  course_id: string;
  title: string;
  difficulty: string;
  questions: QuizQuestionPublic[];
  remaining_quota: number;
}

export interface QuizDetail {
  id: string;
  course_id: string;
  title: string;
  difficulty: string;
  material_ids: string[];
  created_at: string;
  questions: QuizQuestionPublic[];
  attempts: QuizAttemptSummary[];
}

export interface QuizAttemptCreateResponse {
  attempt_id: string;
  quiz_id: string;
  question_order: string[];
  questions: QuizQuestionPublic[];
}

export interface AttemptAnswerResponse {
  question_id: string;
  is_correct: boolean;
  correct_answer: string;
  explanation: string;
  topic: string;
  source: ChatSource;
}

export interface AttemptFinishResponse {
  attempt_id: string;
  quiz_id: string;
  score: number;
  correct_count: number;
  total_questions: number;
  weak_topics: string[];
  finished_at: string;
}

export const quizzesApi = {
  list: (courseId?: string) =>
    apiFetch<QuizListItem[]>(
      courseId ? `/quizzes?course_id=${encodeURIComponent(courseId)}` : "/quizzes",
      { method: "GET" },
    ),
  generate: (data: QuizGenerateInput) =>
    apiFetch<QuizGenerateResponse>("/quizzes/generate", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  get: (quizId: string) =>
    apiFetch<QuizDetail>(`/quizzes/${encodeURIComponent(quizId)}`, {
      method: "GET",
    }),
  createAttempt: (quizId: string) =>
    apiFetch<QuizAttemptCreateResponse>(
      `/quizzes/${encodeURIComponent(quizId)}/attempts`,
      { method: "POST" },
    ),
  submitAnswer: (attemptId: string, questionId: string, answer: string) =>
    apiFetch<AttemptAnswerResponse>(
      `/attempts/${encodeURIComponent(attemptId)}/answers`,
      {
        method: "POST",
        body: JSON.stringify({ question_id: questionId, answer }),
      },
    ),
  finishAttempt: (attemptId: string) =>
    apiFetch<AttemptFinishResponse>(
      `/attempts/${encodeURIComponent(attemptId)}/finish`,
      { method: "POST" },
    ),
};

// ---- P4: Flashcards & Summaries ----

export type FlashcardRating = "again" | "hard" | "good" | "easy";

export interface FlashcardItem {
  id: string;
  course_id: string;
  front: string;
  back: string;
  topic: string;
  source: ChatSource;
  ease: number;
  interval_days: number;
  repetitions: number;
  due_at: string;
}

export interface FlashcardDeckSummary {
  course_id: string;
  course_name: string;
  total_count: number;
  due_count: number;
}

export interface FlashcardGenerateInput {
  course_id: string;
  material_ids?: string[];
  count?: number;
}

export interface FlashcardGenerateResponse {
  created_count: number;
  skipped_duplicates: number;
  message: string;
  cards: FlashcardItem[];
  remaining_quota: number;
}

export const flashcardsApi = {
  decks: () => apiFetch<FlashcardDeckSummary[]>("/flashcards/decks", { method: "GET" }),
  list: (courseId?: string) =>
    apiFetch<FlashcardItem[]>(
      courseId ? `/flashcards?course_id=${encodeURIComponent(courseId)}` : "/flashcards",
      { method: "GET" },
    ),
  due: (courseId?: string) =>
    apiFetch<FlashcardItem[]>(
      courseId
        ? `/flashcards/due?course_id=${encodeURIComponent(courseId)}`
        : "/flashcards/due",
      { method: "GET" },
    ),
  generate: (data: FlashcardGenerateInput) =>
    apiFetch<FlashcardGenerateResponse>("/flashcards/generate", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (
    cardId: string,
    data: { front?: string; back?: string; topic?: string },
  ) =>
    apiFetch<FlashcardItem>(`/flashcards/${encodeURIComponent(cardId)}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  remove: (cardId: string) =>
    apiFetch<{ detail: string }>(`/flashcards/${encodeURIComponent(cardId)}`, {
      method: "DELETE",
    }),
  review: (cardId: string, rating: FlashcardRating) =>
    apiFetch<FlashcardItem>(`/flashcards/${encodeURIComponent(cardId)}/review`, {
      method: "POST",
      body: JSON.stringify({ rating }),
    }),
};

export interface SummarySection {
  heading: string;
  slide_range: string;
  key_points: string[];
}

export interface SummaryDefinition {
  term: string;
  definition: string;
  slide_range: string;
}

export interface SummaryExample {
  title: string;
  description: string;
  slide_range: string;
}

export interface SummaryContent {
  title: string;
  overview: string;
  sections: SummarySection[];
  definitions: SummaryDefinition[];
  examples: SummaryExample[];
}

export interface SummaryItem {
  id: string;
  material_id: string;
  course_id: string;
  filename: string;
  content: SummaryContent;
  cached: boolean;
  created_at: string;
  remaining_quota: number | null;
}

export const summariesApi = {
  list: (courseId?: string) =>
    apiFetch<SummaryItem[]>(
      courseId ? `/summaries?course_id=${encodeURIComponent(courseId)}` : "/summaries",
      { method: "GET" },
    ),
  generate: (materialId: string) =>
    apiFetch<SummaryItem>("/summaries/generate", {
      method: "POST",
      body: JSON.stringify({ material_id: materialId }),
    }),
  get: (summaryId: string) =>
    apiFetch<SummaryItem>(`/summaries/${encodeURIComponent(summaryId)}`, {
      method: "GET",
    }),
  exportUrl: (summaryId: string) =>
    `/api/summaries/${encodeURIComponent(summaryId)}/export`,
};

// ---- P6: Dashboard & Account ----

export interface DashboardDeadline {
  id: string;
  course_id: string;
  course_name: string;
  kind: string;
  title: string;
  due_at: string;
}

export interface DashboardData {
  cards: {
    flashcards_due_today: number;
    average_quiz_score: number | null;
    next_deadline: DashboardDeadline | null;
    indexed_materials: number;
  };
  upcoming_deadlines: DashboardDeadline[];
  due_today: {
    flashcards: { course_id: string; course_name: string; due_count: number }[];
    deadlines: DashboardDeadline[];
  };
  weak_topics: {
    topic: string;
    course_id: string;
    course_name: string;
    quiz_id: string;
    material_ids: string[];
  }[];
  recent_quizzes: {
    attempt_id: string;
    quiz_id: string;
    quiz_title: string;
    course_id: string;
    course_name: string;
    score: number;
    weak_topics: string[];
    finished_at: string;
  }[];
}

export interface SettingsData {
  user: User;
  canvas: CanvasStatus;
}

export const dashboardApi = {
  get: () => apiFetch<DashboardData>("/dashboard", { method: "GET" }),
};

export const accountApi = {
  get: () => apiFetch<SettingsData>("/settings", { method: "GET" }),
  updateName: (full_name: string) =>
    apiFetch<User>("/settings", {
      method: "PUT",
      body: JSON.stringify({ full_name }),
    }),
  changePassword: (current_password: string, new_password: string, new_password_confirm: string) =>
    apiFetch<{ detail: string }>("/settings/password", {
      method: "PUT",
      body: JSON.stringify({ current_password, new_password, new_password_confirm }),
    }),
  deleteAccount: (password: string) =>
    apiFetch<{ detail: string }>("/account", {
      method: "DELETE",
      body: JSON.stringify({ password }),
    }),
};
