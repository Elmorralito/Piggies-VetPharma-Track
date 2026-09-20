import { cookies } from "next/headers";

export const SESSION_COOKIE =
  process.env.SESSION_COOKIE_NAME?.trim() || "vp_session";

export function apiOrigin(): string {
  const origin = process.env.API_ORIGIN?.trim();
  if (!origin) {
    throw new Error("API_ORIGIN is required (server-only FastAPI base URL)");
  }
  return origin.replace(/\/$/, "");
}

export function sessionCookieSecure(): boolean {
  return process.env.SESSION_COOKIE_SECURE === "true";
}

export async function readSessionToken(): Promise<string | null> {
  const jar = await cookies();
  return jar.get(SESSION_COOKIE)?.value ?? null;
}
