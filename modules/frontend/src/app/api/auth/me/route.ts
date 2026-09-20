import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import { ApiClientError } from "@/lib/errors";
import { readSessionToken } from "@/lib/session";
import type { AuthContext } from "@/lib/types";

export async function GET() {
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

  try {
    const me = await backendFetch<AuthContext>("/api/v1/auth/me", { token });
    return NextResponse.json(me);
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
          error_code: "SESSION_INVALID",
          message: "Unable to resolve session",
        },
      },
      { status: 502 },
    );
  }
}
