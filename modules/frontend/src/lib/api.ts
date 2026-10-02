import { getActiveLocale, getActiveMessages } from "@/i18n/LocaleProvider";
import {
  ApiClientError,
  type ApiErrorBody,
  guidanceForError,
  hasMappedErrorGuidance,
} from "@/lib/errors";

type ClientOptions = {
  method?: string;
  body?: unknown;
  searchParams?: Record<string, string | string[] | undefined>;
  /** Stable key for one user submit; retries must reuse the same value. */
  idempotencyKey?: string;
};

function buildUrl(path: string, searchParams?: Record<string, string | string[] | undefined>) {
  const url = new URL(path, typeof window === "undefined" ? "http://localhost" : window.location.origin);
  if (searchParams) {
    for (const [key, value] of Object.entries(searchParams)) {
      if (Array.isArray(value)) {
        for (const entry of value) {
          if (entry !== "") url.searchParams.append(key, entry);
        }
        continue;
      }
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
    const { common } = getActiveMessages();
    throw new ApiClientError(response.status, {
      error: {
        error_code: "CLIENT_ERROR",
        message:
          text ||
          common.requestFailed.replace("{status}", String(response.status)),
      },
    });
  }

  return parsed as T;
}

export function formatApiError(err: unknown): { title: string; guidance: string } {
  if (err instanceof ApiClientError) {
    const guidance = guidanceForError(err.errorCode);
    // Known codes: stable code + locale guidance (avoid English backend message).
    if (hasMappedErrorGuidance(err.errorCode)) {
      return { title: err.errorCode, guidance };
    }
    // Unmapped: keep backend detail only for English; Spanish gets defaultGuidance.
    if (getActiveLocale() === "en_US") {
      return {
        title: `${err.errorCode}: ${err.message}`,
        guidance,
      };
    }
    return { title: err.errorCode, guidance };
  }
  const { common } = getActiveMessages();
  return {
    title: err instanceof Error ? err.message : common.unexpectedError,
    guidance: common.retryGuidance,
  };
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
