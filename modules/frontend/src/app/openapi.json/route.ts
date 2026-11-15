import { NextResponse } from "next/server";

import { apiOrigin, readSessionToken } from "@/lib/session";

/** Session-gated proxy to FastAPI OpenAPI schema (Swagger UI loads this). */
export async function GET() {
  const token = await readSessionToken();
  if (!token) {
    return NextResponse.json(
      { error: { error_code: "UNAUTHORIZED", message: "Sign in required" } },
      { status: 401 },
    );
  }

  try {
    const upstream = await fetch(`${apiOrigin()}/openapi.json`, {
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    const body = await upstream.text();
    return new NextResponse(body, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return NextResponse.json(
      { error: { error_code: "PROXY_ERROR", message: "Upstream request failed" } },
      { status: 502 },
    );
  }
}
