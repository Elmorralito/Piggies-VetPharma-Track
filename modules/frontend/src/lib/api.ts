import { ApiClientError, type ApiErrorBody, guidanceForError } from "@/lib/errors";

type ClientOptions = {
  method?: string;
  body?: unknown;
  searchParams?: Record<string, string | undefined>;
  /** Stable key for one user submit; retries must reuse the same value. */
  idempotencyKey?: string;
};

function buildUrl(path: string, searchParams?: Record<string, string | undefined>) {
  const url = new URL(path, typeof window === "undefined" ? "http://localhost" : window.location.origin);
  if (searchParams) {
    for (const [key, value] of Object.entries(searchParams)) {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, value);
      }
    }
  }
  return `${url.pathname}${url.search}`;
}

/** Browser → same-origin BFF proxy (JWT stays in httpOnly cookie). */
export async function apiFetch<T>(path: string, options: ClientOptions = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (method !== "GET" && method !== "HEAD") {
    headers["Content-Type"] = "application/json";
    if (options.idempotencyKey) {
      headers["Idempotency-Key"] = options.idempotencyKey;
    }
  }

  const proxyPath = path.startsWith("/api/")
    ? path
    : `/api/proxy/${path.replace(/^\//, "")}`;

  const response = await fetch(buildUrl(proxyPath, options.searchParams), {
    method,
    headers,
    body:
      method === "GET" || method === "HEAD" || options.body === undefined
        ? undefined
        : JSON.stringify(options.body),
    credentials: "same-origin",
  });

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text) as unknown;
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const errBody = parsed as ApiErrorBody | null;
    if (errBody?.error?.error_code) {
      throw new ApiClientError(response.status, errBody);
    }
    throw new ApiClientError(response.status, {
      error: {
        error_code: "CLIENT_ERROR",
        message: text || `Request failed (${response.status})`,
      },
    });
  }

  return parsed as T;
}

export function formatApiError(err: unknown): { title: string; guidance: string } {
  if (err instanceof ApiClientError) {
    return {
      title: `${err.errorCode}: ${err.message}`,
      guidance: guidanceForError(err.errorCode),
    };
  }
  return {
    title: err instanceof Error ? err.message : "Unexpected error",
    guidance: "Retry the action. If it persists, check your site role grants.",
  };
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
