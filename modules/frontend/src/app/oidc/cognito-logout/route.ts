import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";

import { applyAuthResponseHeaders, publicRequestOrigin } from "@/lib/auth-http";

const NONCE_RE = /^[A-Za-z0-9+/_-]{16,}={0,2}$/;

/**
 * Bridge after app logout: clear path is same-origin HTML, then navigate to Cognito
 * /logout → /logged-out. Returning 303 straight to Cognito breaks under CSP
 * `form-action 'self'` (form POST redirect chains cannot leave the origin).
 */
export function GET(request: NextRequest) {
  const origin = publicRequestOrigin(request);
  const fallback = new URL("/logged-out", origin).toString();
  const base = process.env.COGNITO_HOSTED_UI_BASE_URL?.trim().replace(/\/$/, "");
  const clientId = process.env.COGNITO_APP_CLIENT_ID?.trim();
  const logoutPath = process.env.COGNITO_LOGOUT_URI?.trim() || "/";
  const logoutUri = new URL(logoutPath, origin).toString();

  let target = fallback;
  if (base && clientId) {
    const cognitoLogout = new URL("/logout", `${base}/`);
    cognitoLogout.searchParams.set("client_id", clientId);
    cognitoLogout.searchParams.set("logout_uri", logoutUri);
    target = cognitoLogout.toString();
  }

  const attrTarget = target
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;");
  const rawNonce = request.headers.get("x-nonce");
  const nonce = rawNonce && NONCE_RE.test(rawNonce) ? rawNonce : null;
  const nonceAttr = nonce ? ` nonce="${nonce}"` : "";
  const safeTarget = JSON.stringify(target);
  const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta http-equiv="refresh" content="0;url=${attrTarget}"/>
  <title>Signing out…</title>
</head>
<body>
  <p>Signing out…</p>
  <p><a href="${attrTarget}">Continue</a></p>
  <script${nonceAttr}>location.replace(${safeTarget})</script>
</body>
</html>`;

  const response = new NextResponse(html, {
    status: 200,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
    },
  });
  return applyAuthResponseHeaders(response);
}
