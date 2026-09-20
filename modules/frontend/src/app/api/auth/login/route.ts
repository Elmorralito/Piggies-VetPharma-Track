import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import { ApiClientError } from "@/lib/errors";
import {
  SESSION_COOKIE,
  sessionCookieSecure,
} from "@/lib/session";

export async function POST(request: Request) {
  let body: { tenant_slug?: string; email?: string; password?: string };
  try {
    body = (await request.json()) as typeof body;
  } catch {
    return NextResponse.json(
      {
        error: {
          error_code: "VALIDATION_ERROR",
          message: "Invalid JSON body",
        },
      },
      { status: 422 },
    );
  }

  const tenant_slug = body.tenant_slug?.trim() ?? "";
  const email = body.email?.trim() ?? "";
  const password = body.password ?? "";

  if (!tenant_slug || !email || !password) {
    return NextResponse.json(
      {
        error: {
          error_code: "VALIDATION_ERROR",
          message: "tenant_slug, email, and password are required",
        },
      },
      { status: 422 },
    );
  }

  try {
    const token = await backendFetch<{
      access_token: string;
      token_type: string;
      expires_in: number;
    }>("/api/v1/auth/token", {
      method: "POST",
      body: { tenant_slug, email, password },
      token: null,
    });

    const response = NextResponse.json({
      ok: true,
      expires_in: token.expires_in,
    });
    response.cookies.set({
      name: SESSION_COOKIE,
      value: token.access_token,
      httpOnly: true,
      secure: sessionCookieSecure(),
      sameSite: "strict",
      path: "/",
      maxAge: token.expires_in,
    });
    return response;
  } catch (err) {
    if (err instanceof ApiClientError) {
      return NextResponse.json(
        {
          error: {
            error_code: err.errorCode,
            message: err.message,
            details: err.details,
          },
        },
        { status: err.status },
      );
    }
    return NextResponse.json(
      {
        error: {
          error_code: "LOGIN_FAILED",
          message: "Unable to sign in",
        },
      },
      { status: 502 },
    );
  }
}
