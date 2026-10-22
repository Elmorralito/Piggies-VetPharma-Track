import { NextResponse } from "next/server";

import { applyAuthResponseHeaders } from "@/lib/auth-http";
import { backendFetch } from "@/lib/backend";
import { stateSecret } from "@/lib/oauth-server";

export async function GET() {
  const disabled = { google: false, github: false };
  if (stateSecret() == null) {
    return applyAuthResponseHeaders(NextResponse.json(disabled));
  }
  try {
    const body = await backendFetch<{ google?: boolean; github?: boolean }>(
      "/api/v1/auth/oauth/providers",
    );
    return applyAuthResponseHeaders(
      NextResponse.json({
        google: body.google === true,
        github: body.github === true,
      }),
    );
  } catch {
    return applyAuthResponseHeaders(NextResponse.json(disabled));
  }
}
