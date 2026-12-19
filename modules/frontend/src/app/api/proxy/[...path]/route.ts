import { NextResponse } from "next/server";

import { clearSessionCookie, SESSION_END_CODES } from "@/lib/auth-http";
import { backendFetch } from "@/lib/backend";
import { ApiClientError } from "@/lib/errors";
import { readSessionToken } from "@/lib/session";

type RouteContext = { params: Promise<{ path: string[] }> };

/** Cap mirrored auth BFF limits — stops oversized proxy bodies before upstream. */
const PROXY_BODY_BYTES = 1_048_576;

async function proxy(request: Request, context: RouteContext) {
  const token = await readSessionToken();
  if (!token) {
    return NextResponse.json(
      {
        error: {
          error_code: "UNAUTHORIZED",
          message: "Sign in required",
        },
      },
      { status: 401 },
    );
  }

  const { path } = await context.params;
  const upstreamPath = `/api/v1/${path.join("/")}`;
  const incoming = new URL(request.url);
  const searchParams: Record<string, string> = {};
  incoming.searchParams.forEach((value, key) => {
    searchParams[key] = value;
  });

  let body: unknown;
  const method = request.method.toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    const text = await request.text();
    if (text.length > PROXY_BODY_BYTES) {
      return NextResponse.json(
        {
          error: {
            error_code: "PAYLOAD_TOO_LARGE",
            message: "Request body too large",
          },
        },
        { status: 413 },
      );
    }
    if (text) {
      try {
        body = JSON.parse(text);
      } catch {
        return NextResponse.json(
          {
            error: {
              error_code: "INVALID_JSON",
              message: "Request body must be valid JSON",
            },
          },
          { status: 400 },
        );
      }
    }
  }

  const idempotencyKey = request.headers.get("Idempotency-Key") ?? undefined;

  try {
    const data = await backendFetch<unknown>(upstreamPath, {
      method,
      body,
      searchParams,
      idempotencyKey,
      token,
    });
    return NextResponse.json(data ?? {});
  } catch (err) {
    if (err instanceof ApiClientError) {
      const response = NextResponse.json(
        {
          error: {
            error_code: err.errorCode,
            message: err.message,
            details: err.details,
            ...(err.correlationId ? { correlation_id: err.correlationId } : {}),
          },
        },
        { status: err.status },
      );
      if (err.status === 401 && SESSION_END_CODES.has(err.errorCode)) {
        clearSessionCookie(response);
      }
      return response;
    }
    return NextResponse.json(
      {
        error: {
          error_code: "PROXY_ERROR",
          message: "Upstream request failed",
        },
      },
      { status: 502 },
    );
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
