import { NextResponse } from "next/server";

import { sessionCookieSecure } from "@/lib/session";
import {
  createHash,
  createHmac,
  randomBytes,
  timingSafeEqual,
} from "crypto";

export const COGNITO_TXN_COOKIE = "vp_cognito_txn";
export const COGNITO_TXN_PATH = "/api/auth/cognito";
export const COGNITO_TXN_MAX_AGE_SECONDS = 10 * 60;

export type CognitoFederatedIdp = "Google" | "GitHub";

export type CognitoTxn = {
  state: string;
  codeVerifier: string;
  redirectUri: string;
  nextPath: string;
  identityProvider: CognitoFederatedIdp | "";
  exp: number;
};

export function cognitoHostedUiBase(): string | null {
  const base = process.env.COGNITO_HOSTED_UI_BASE_URL?.trim().replace(/\/$/, "");
  return base || null;
}

export function cognitoAppClientId(): string | null {
  const id = process.env.COGNITO_APP_CLIENT_ID?.trim();
  return id || null;
}

export function isCognitoAuthorizeUrl(raw: string): boolean {
  const base = cognitoHostedUiBase();
  if (!base) return false;
  try {
    const url = new URL(raw);
    const expected = new URL(base);
    return (
      url.origin === expected.origin &&
      url.pathname === "/oauth2/authorize" &&
      !url.searchParams.has("client_secret")
    );
  } catch {
    return false;
  }
}

export function newPkcePair(): { verifier: string; challenge: string } {
  const verifier = randomBytes(32).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  return { verifier, challenge };
}

export function randomToken(): string {
  return randomBytes(32).toString("base64url");
}

function stateSecret(): string | null {
  const secret = process.env.OAUTH_STATE_SECRET?.trim() ?? "";
  return secret.length >= 32 ? secret : null;
}

function fixedEqual(left: string, right: string): boolean {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  if (a.length !== b.length || a.length === 0) return false;
  return timingSafeEqual(a, b);
}

export function setCognitoTxnCookie(response: NextResponse, txn: CognitoTxn): void {
  const secret = stateSecret();
  if (secret == null) throw new Error("OAUTH_STATE_SECRET is not configured");
  const payload = Buffer.from(JSON.stringify(txn), "utf8").toString("base64url");
  const mac = createHmac("sha256", secret).update(payload).digest("base64url");
  response.cookies.set({
    name: COGNITO_TXN_COOKIE,
    value: `${payload}.${mac}`,
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "lax",
    path: COGNITO_TXN_PATH,
    maxAge: COGNITO_TXN_MAX_AGE_SECONDS,
  });
}

export function clearCognitoTxnCookie(response: NextResponse): void {
  response.cookies.set({
    name: COGNITO_TXN_COOKIE,
    value: "",
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "lax",
    path: COGNITO_TXN_PATH,
    maxAge: 0,
    expires: new Date(0),
  });
}

export function openCognitoTxn(
  sealed: string | undefined,
  nowSeconds = Math.floor(Date.now() / 1000),
): CognitoTxn | null {
  const secret = stateSecret();
  if (!sealed || secret == null) return null;
  const dot = sealed.lastIndexOf(".");
  if (dot <= 0) return null;
  const payload = sealed.slice(0, dot);
  const mac = sealed.slice(dot + 1);
  const expected = createHmac("sha256", secret).update(payload).digest("base64url");
  if (!fixedEqual(mac, expected)) return null;
  try {
    const parsed = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as CognitoTxn;
    if (
      typeof parsed.state !== "string" ||
      typeof parsed.codeVerifier !== "string" ||
      typeof parsed.redirectUri !== "string" ||
      typeof parsed.nextPath !== "string" ||
      typeof parsed.exp !== "number"
    ) {
      return null;
    }
    if (parsed.exp <= nowSeconds) return null;
    return parsed;
  } catch {
    return null;
  }
}

/** Map app locale to Cognito Managed Login lang= code. */
export function cognitoLangFromLocale(locale: string | null | undefined): string | null {
  if (!locale) return null;
  if (locale.startsWith("es")) return "es";
  if (locale.startsWith("en")) return "en";
  return null;
}
