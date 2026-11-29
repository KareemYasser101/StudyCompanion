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

export const canvasApi = {
  status: () =>
    apiFetch<CanvasStatus>("/canvas/status", {
      method: "GET",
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
