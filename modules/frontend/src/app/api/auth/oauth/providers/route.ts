import { NextResponse } from "next/server";

import { applyAuthResponseHeaders } from "@/lib/auth-http";
import { backendFetch } from "@/lib/backend";
import { stateSecret } from "@/lib/oauth-server";

const disabled = {
  google: false,
  github: false,
  cognito: false,
  direct_portal: true,
};

export async function GET() {
  try {
    const body = await backendFetch<{
      google?: boolean;
      github?: boolean;
      cognito?: boolean;
      direct_portal?: boolean;
    }>("/api/v1/auth/oauth/providers");
    const oauthSecret = stateSecret();
    return applyAuthResponseHeaders(
      NextResponse.json({
        // Direct Google/GitHub buttons need the PKCE state secret on the BFF.
        google: oauthSecret != null && body.google === true,
        github: oauthSecret != null && body.github === true,
        cognito: body.cognito === true,
        direct_portal: body.direct_portal !== false,
      }),
    );
  } catch {
    return applyAuthResponseHeaders(NextResponse.json(disabled));
  }
}
