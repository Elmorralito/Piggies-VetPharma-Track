import { NextResponse } from "next/server";

import { backendFetch } from "@/lib/backend";
import { readSessionToken } from "@/lib/session";

type HealthSummary = {
  version?: string;
  release?: string | null;
};

/** Release tag and API version for the admin console. Session required; body stays non-sensitive. */
export async function GET() {
  const token = await readSessionToken();
  if (!token) {
    return NextResponse.json(
      { error: { error_code: "UNAUTHORIZED", message: "Sign in required" } },
      { status: 401 },
    );
  }

  try {
    const health = await backendFetch<HealthSummary>("/health", { token });
    return NextResponse.json({
      api_version: health.version ?? "",
      release: health.release ?? "",
    });
  } catch {
    return NextResponse.json(
      { error: { error_code: "PROXY_ERROR", message: "Upstream request failed" } },
      { status: 502 },
    );
  }
}
