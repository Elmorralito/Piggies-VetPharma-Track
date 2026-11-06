import { randomUUID } from "crypto";

import { ApiClientError, type ApiErrorBody } from "@/lib/errors";
import { apiOrigin } from "@/lib/session";

type BackendFetchOptions = {
  method?: string;
  body?: unknown;
  searchParams?: Record<string, string | undefined>;
  token?: string | null;
  idempotencyKey?: string;
  correlationId?: string;
};

export async function backendFetch<T>(
  path: string,
  options: BackendFetchOptions = {},
): Promise<T> {
  const origin = apiOrigin();
  const url = new URL(path.startsWith("http") ? path : `${origin}${path}`);
  if (options.searchParams) {
    for (const [key, value] of Object.entries(options.searchParams)) {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, value);
      }
    }
  }

  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Correlation-ID": options.correlationId ?? randomUUID(),
  };

  if (options.token) {
    headers.Authorization = `Bearer ${options.token}`;
  }

  const method = (options.method ?? "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    headers["Content-Type"] = "application/json";
    if (options.idempotencyKey) {
      headers["Idempotency-Key"] = options.idempotencyKey;
    } else if (method === "POST" || method === "PUT" || method === "PATCH") {
      // Password login and OAuth start/callback do not require Idempotency-Key.
      if (
        !path.includes("/auth/token") &&
        !path.includes("/auth/oauth/") &&
        !path.includes("/auth/tenant-access-requests")
      ) {
        headers["Idempotency-Key"] = randomUUID();
      }
    }
  }

  const response = await fetch(url, {
    method,
    headers,
    body:
      method === "GET" || method === "HEAD" || options.body === undefined
        ? undefined
        : JSON.stringify(options.body),
    cache: "no-store",
  });

  if (response.status === 204) {
    return undefined as T;
  }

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
    if (response.status === 429 || text.trim() === "local_rate_limited") {
      const retryRaw = response.headers.get("retry-after");
      const retryAfter = retryRaw ? Number.parseInt(retryRaw, 10) : Number.NaN;
      throw new ApiClientError(429, {
        error: {
          error_code: "LOCAL_RATE_LIMITED",
          message: "local_rate_limited",
          details: {
            path: url.pathname + url.search,
            method,
            ...(Number.isFinite(retryAfter) ? { retry_after_seconds: retryAfter } : {}),
          },
        },
      });
    }
    const errBody = parsed as ApiErrorBody | null;
    if (errBody?.error?.error_code) {
      throw new ApiClientError(response.status, errBody);
    }
    throw new ApiClientError(response.status, {
      error: {
        error_code: "UPSTREAM_ERROR",
        message: text || `Upstream returned ${response.status}`,
      },
    });
  }

  return parsed as T;
}
