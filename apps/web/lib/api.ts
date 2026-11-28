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
