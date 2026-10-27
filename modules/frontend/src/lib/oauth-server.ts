import { createHash, randomBytes } from "crypto";
import { NextResponse } from "next/server";

import { sessionCookieSecure } from "@/lib/session";
import {
  OAUTH_TXN_COOKIE,
  OAUTH_TXN_MAX_AGE_SECONDS,
  OAUTH_TXN_PATH,
  TENANT_CHOICE_COOKIE,
  TENANT_CHOICE_MAX_AGE_SECONDS,
  TENANT_CHOICE_PATH,
  type OAuthTransaction,
  type TenantChoiceTransaction,
  sealOAuthTransaction,
  sealTenantChoice,
} from "@/lib/oauth-transaction";

export function stateSecret(): string | null {
  const secret = process.env.OAUTH_STATE_SECRET?.trim() ?? "";
  return secret.length >= 32 ? secret : null;
}

export function newPkcePair(): { verifier: string; challenge: string } {
  const verifier = randomBytes(32).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  return { verifier, challenge };
}

export function randomToken(): string {
  return randomBytes(32).toString("base64url");
}

export function setOAuthTransactionCookie(response: NextResponse, transaction: OAuthTransaction): void {
  const secret = stateSecret();
  if (secret == null) {
    throw new Error("OAUTH_STATE_SECRET is not configured");
  }
  response.cookies.set({
    name: OAUTH_TXN_COOKIE,
    value: sealOAuthTransaction(transaction, secret),
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "lax",
    path: OAUTH_TXN_PATH,
    maxAge: OAUTH_TXN_MAX_AGE_SECONDS,
  });
}

export function setTenantChoiceCookie(response: NextResponse, choice: TenantChoiceTransaction): void {
  const secret = stateSecret();
  if (secret == null) {
    throw new Error("OAUTH_STATE_SECRET is not configured");
  }
  response.cookies.set({
    name: TENANT_CHOICE_COOKIE,
    value: sealTenantChoice(choice, secret),
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "lax",
    path: TENANT_CHOICE_PATH,
    maxAge: TENANT_CHOICE_MAX_AGE_SECONDS,
  });
}

export function clearTenantChoiceCookie(response: NextResponse): void {
  const cleared = {
    name: TENANT_CHOICE_COOKIE,
    value: "",
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "lax" as const,
    maxAge: 0,
    expires: new Date(0),
  };
  response.cookies.set({ ...cleared, path: TENANT_CHOICE_PATH });
  // Drop legacy Path=/api/auth/oauth cookies from earlier builds.
  response.cookies.set({ ...cleared, path: OAUTH_TXN_PATH });
}

export function clearOAuthTransactionCookie(response: NextResponse): void {
  response.cookies.set({
    name: OAUTH_TXN_COOKIE,
    value: "",
    httpOnly: true,
    secure: sessionCookieSecure(),
    sameSite: "lax",
    path: OAUTH_TXN_PATH,
    maxAge: 0,
    expires: new Date(0),
  });
}
