import { NextResponse } from "next/server";

import { apiOrigin, readSessionToken } from "@/lib/session";

const NONCE_RE = /^[A-Za-z0-9+/_-]{16,}={0,2}$/;

/**
 * Same-origin Swagger UI (avoids external CDN egress dependencies).
 * FastAPI /docs HTML points at jsDelivr and expects SwaggerUIStandalonePreset on
 * the bundle; we serve a local shell with bundle + standalone-preset + external init.
 */
function swaggerHtml(nonce: string | null): string {
  const nonceAttr = nonce ? ` nonce="${nonce}"` : "";
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Piggies VetPharma Track - Swagger UI</title>
  <link rel="stylesheet" href="/swagger-ui/swagger-ui.css"/>
</head>
<body>
  <div id="swagger-ui"></div>
  <script${nonceAttr} src="/swagger-ui/swagger-ui-bundle.js"></script>
  <script${nonceAttr} src="/swagger-ui/swagger-ui-standalone-preset.js"></script>
  <script${nonceAttr} src="/swagger-ui/swagger-init.js"></script>
</body>
</html>`;
}

/** Session-gated OpenAPI docs UI (spec still proxied from FastAPI). */
export async function GET(request: Request) {
  const token = await readSessionToken();
  if (!token) {
    return NextResponse.json(
      { error: { error_code: "UNAUTHORIZED", message: "Sign in required" } },
      { status: 401 },
    );
  }

  // Probe upstream so a down API yields 502 rather than an empty shell.
  try {
    const upstream = await fetch(`${apiOrigin()}/openapi.json`, {
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    if (!upstream.ok) {
      return NextResponse.json(
        { error: { error_code: "PROXY_ERROR", message: "Upstream OpenAPI unavailable" } },
        { status: 502 },
      );
    }
  } catch {
    return NextResponse.json(
      { error: { error_code: "PROXY_ERROR", message: "Upstream request failed" } },
      { status: 502 },
    );
  }

  const rawNonce = request.headers.get("x-nonce");
  const nonce = rawNonce && NONCE_RE.test(rawNonce) ? rawNonce : null;

  return new NextResponse(swaggerHtml(nonce), {
    status: 200,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}
