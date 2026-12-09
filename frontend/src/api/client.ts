// Thin fetch wrapper for the /api/v1 HTTP contract (docs/architecture/api.md).
// Same-origin cookie session; errors are RFC 9457 problem+json and surface as ApiError.
import type { GateBlocker, ProblemDetails } from "./types";

export const API_BASE = "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly title: string;
  readonly detail: string | null;
  readonly errors: { loc: (string | number)[]; msg: string }[];
  readonly blockers: GateBlocker[];

  constructor(status: number, problem: ProblemDetails) {
    const title = problem.title ?? `Request failed (${status})`;
    super(problem.detail ? `${title}: ${problem.detail}` : title);
    this.name = "ApiError";
    this.status = status;
    this.title = title;
    this.detail = problem.detail ?? null;
    this.errors = problem.errors ?? [];
    this.blockers = problem.blockers ?? [];
  }
}

type Query = Record<string, string | number | boolean | null | undefined>;

export function apiUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
    }
  }
  const qs = params.toString();
  return `${API_BASE}${path}${qs ? `?${qs}` : ""}`;
}

function redirectToLogin(): void {
  if (window.location.pathname === "/login") return;
  const next = encodeURIComponent(window.location.pathname + window.location.search);
  window.location.assign(`/login?next=${next}`);
}

async function readProblem(res: Response): Promise<ProblemDetails> {
  const type = res.headers.get("content-type") ?? "";
  if (type.includes("json")) {
    try {
      const body: unknown = await res.json();
      if (body && typeof body === "object") {
        const problem = body as ProblemDetails & { detail?: unknown };
        // FastAPI's default 422 body is {detail: [...]}; fold it into `errors`.
        if (Array.isArray(problem.detail)) {
          return {
            title: "Validation error",
            status: res.status,
            errors: problem.detail as ProblemDetails["errors"],
          };
        }
        return problem;
      }
    } catch {
      // fall through to a generic problem
    }
  }
  return { title: res.statusText || `HTTP ${res.status}`, status: res.status };
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  query?: Query;
  /** Skip the automatic redirect to /login on 401 (used by the session probe and the login form). */
  allowUnauthenticated?: boolean;
}

async function send(path: string, opts: RequestOptions, init: RequestInit): Promise<Response> {
  const res = await fetch(apiUrl(path, opts.query), {
    credentials: "include",
    ...init,
    method: opts.method ?? "GET",
  });
  if (!res.ok) {
    if (res.status === 401 && !opts.allowUnauthenticated) redirectToLogin();
    throw new ApiError(res.status, await readProblem(res));
  }
  return res;
}

/** JSON request. Returns `null` for 204 / empty bodies. */
export async function apiRequest<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  let body: BodyInit | undefined;
  if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await send(path, opts, { headers, body });
  if (res.status === 204) return null as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : null) as T;
}

export const api = {
  get: <T>(path: string, query?: Query, opts: Omit<RequestOptions, "query"> = {}) =>
    apiRequest<T>(path, { ...opts, query }),
  post: <T>(path: string, body?: unknown) => apiRequest<T>(path, { method: "POST", body }),
  patch: <T>(path: string, body: unknown) => apiRequest<T>(path, { method: "PATCH", body }),
  put: <T>(path: string, body: unknown) => apiRequest<T>(path, { method: "PUT", body }),
};

/** Multipart upload; `fields` become form parts next to the file. */
export async function apiUpload<T>(
  path: string,
  file: File,
  fields: Record<string, string | null | undefined>,
): Promise<T> {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) {
    if (value !== undefined && value !== null && value !== "") form.append(key, value);
  }
  form.append("file", file);
  const res = await send(path, { method: "POST" }, { body: form, headers: { Accept: "application/json" } });
  return (await res.json()) as T;
}

function filenameFrom(res: Response, fallback: string): string {
  const disposition = res.headers.get("content-disposition") ?? "";
  const star = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (star?.[1]) return decodeURIComponent(star[1]);
  const plain = /filename="?([^";]+)"?/i.exec(disposition);
  return plain?.[1] ?? fallback;
}

/** Authenticated download: fetches as a blob and saves it through a temporary object URL. */
export async function downloadFile(path: string, query?: Query, fallbackName = "download"): Promise<void> {
  const res = await send(path, { query }, {});
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filenameFrom(res, fallbackName);
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Human-readable message for any thrown value. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const parts = [error.title];
    if (error.detail) parts.push(error.detail);
    for (const e of error.errors) parts.push(`${e.loc.filter((l) => l !== "body").join(".")}: ${e.msg}`);
    return parts.join(" — ");
  }
  if (error instanceof Error) return error.message;
  return "Unexpected error";
}
