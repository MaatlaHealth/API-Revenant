// The one place requests leave the application. It attaches the admin token,
// turns error bodies into ApiError, and names the "backend unreachable" state.

const TOKEN_KEY = "revenant.adminToken";
export const UNAUTHENTICATED_EVENT = "revenant:unauthenticated";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  "",
);

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: unknown[] = [],
  ) {
    super(message);
    this.name = "ApiError";
  }

  get unreachable(): boolean {
    return this.code === "backend_unreachable";
  }
}

// The token is typed by the operator and kept for this browser tab only.
export function getToken(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string): void {
  window.sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  try {
    window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    // Nothing to clear.
  }
}

export type Query = Record<string, string | number | boolean | null | undefined>;

export function buildUrl(path: string, query?: Query): string {
  const search = new URLSearchParams();
  for (const [name, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined && value !== "") search.set(name, String(value));
  }
  const text = search.toString();
  return `${API_URL}${path}${text ? `?${text}` : ""}`;
}

export async function errorFrom(response: Response): Promise<ApiError> {
  let code = `http_${response.status}`;
  let message = `The backend answered ${response.status}.`;
  let details: unknown[] = [];
  try {
    const body: unknown = await response.json();
    if (body && typeof body === "object" && "error" in body) {
      const error = (body as { error: { code?: unknown; message?: unknown; details?: unknown } })
        .error;
      if (typeof error.code === "string") code = error.code;
      if (typeof error.message === "string") message = error.message;
      if (Array.isArray(error.details)) details = error.details;
    }
  } catch {
    // Not JSON: keep the status-based message.
  }
  return new ApiError(response.status, code, message, details);
}

interface Options {
  query?: Query;
  json?: unknown;
  form?: FormData;
  token?: string;
}

export async function request<T>(method: string, path: string, options: Options = {}): Promise<T> {
  const token = options.token ?? getToken();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (options.form) {
    body = options.form;
  } else if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  }
  let response: Response;
  try {
    response = await fetch(buildUrl(path, options.query), {
      method,
      headers,
      body,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      0,
      "backend_unreachable",
      `The backend at ${API_URL} cannot be reached. Check that it is running and that this ` +
        "site's origin is listed in REVENANT_CORS_ORIGINS.",
    );
  }
  if (response.status === 401 && options.token === undefined) {
    clearToken();
    window.dispatchEvent(new Event(UNAUTHENTICATED_EVENT));
  }
  if (!response.ok) throw await errorFrom(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, { query }),
  post: <T>(path: string, json?: unknown) => request<T>("POST", path, { json }),
  put: <T>(path: string, json?: unknown) => request<T>("PUT", path, { json }),
  patch: <T>(path: string, json?: unknown) => request<T>("PATCH", path, { json }),
  delete: <T>(path: string) => request<T>("DELETE", path),
  upload: <T>(path: string, form: FormData) => request<T>("POST", path, { form }),
};

export function projectPath(projectId: string, rest = ""): string {
  return `/api/v1/projects/${encodeURIComponent(projectId)}${rest}`;
}
