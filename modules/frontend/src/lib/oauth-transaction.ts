import { createHmac, timingSafeEqual } from "crypto";

export const OAUTH_TXN_COOKIE = "vp_oauth_txn";
export const OAUTH_TXN_MAX_AGE_SECONDS = 10 * 60;
export const OAUTH_TXN_PATH = "/api/auth/oauth";
/** Covers oauth/* and access-request (not cognito txn cookies). */
export const TENANT_CHOICE_PATH = "/api/auth";
export const TENANT_CHOICE_COOKIE = "vp_tenant_choice";
export const TENANT_CHOICE_MAX_AGE_SECONDS = 5 * 60;

export type OAuthProviderName = "google" | "github";

export type TenantChoice = {
  slug: string;
  name: string;
};

export type TenantChoiceTransaction = {
  selectionToken: string;
  tenants: TenantChoice[];
  nextPath: string;
  exp: number;
};

export type OAuthTransaction = {
  provider: OAuthProviderName;
  state: string;
  codeVerifier: string;
  nonce: string;
  tenantSlug: string;
  redirectUri: string;
  nextPath: string;
  exp: number;
};

const PROVIDERS = new Set<OAuthProviderName>(["google", "github"]);

export function isOAuthProvider(value: string): value is OAuthProviderName {
  return value === "google" || value === "github";
}

export function sealOAuthTransaction(transaction: OAuthTransaction, secret: string): string {
  const payload = Buffer.from(JSON.stringify(transaction), "utf8").toString("base64url");
  const mac = createHmac("sha256", secret).update(payload).digest("base64url");
  return `${payload}.${mac}`;
}

export function openOAuthTransaction(
  sealed: string | undefined,
  secret: string,
  nowSeconds = Math.floor(Date.now() / 1000),
): OAuthTransaction | null {
  if (!sealed || secret.length < 32) return null;
  const dot = sealed.lastIndexOf(".");
  if (dot <= 0) return null;
  const payload = sealed.slice(0, dot);
  const mac = sealed.slice(dot + 1);
  const expected = createHmac("sha256", secret).update(payload).digest("base64url");
  if (!fixedEqual(mac, expected)) return null;
  try {
    const parsed = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as OAuthTransaction;
    if (!isTransaction(parsed)) return null;
    if (parsed.exp <= nowSeconds) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function statesMatch(expected: string, actual: string): boolean {
  return fixedEqual(expected, actual);
}

export function isAllowedAuthorizationUrl(provider: OAuthProviderName, raw: string): boolean {
  try {
    const url = new URL(raw);
    if (url.searchParams.has("client_secret") || url.username || url.password) return false;
    if (provider === "google") {
      return url.origin === "https://accounts.google.com" && url.pathname === "/o/oauth2/v2/auth";
    }
    return url.origin === "https://github.com" && url.pathname === "/login/oauth/authorize";
  } catch {
    return false;
  }
}

function fixedEqual(left: string, right: string): boolean {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  if (a.length !== b.length || a.length === 0) return false;
  return timingSafeEqual(a, b);
}

export function sealTenantChoice(choice: TenantChoiceTransaction, secret: string): string {
  const payload = Buffer.from(JSON.stringify(choice), "utf8").toString("base64url");
  const mac = createHmac("sha256", secret).update(payload).digest("base64url");
  return `${payload}.${mac}`;
}

export function openTenantChoice(
  sealed: string | undefined,
  secret: string,
  nowSeconds = Math.floor(Date.now() / 1000),
): TenantChoiceTransaction | null {
  if (!sealed || secret.length < 32) return null;
  const dot = sealed.lastIndexOf(".");
  if (dot <= 0) return null;
  const payload = sealed.slice(0, dot);
  const mac = sealed.slice(dot + 1);
  const expected = createHmac("sha256", secret).update(payload).digest("base64url");
  if (!fixedEqual(mac, expected)) return null;
  try {
    const parsed = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as TenantChoiceTransaction;
    if (!isTenantChoice(parsed) || parsed.exp <= nowSeconds) return null;
    return parsed;
  } catch {
    return null;
  }
}

function isTenantChoice(value: unknown): value is TenantChoiceTransaction {
  if (value == null || typeof value !== "object") return false;
  const record = value as Record<string, unknown>;
  return (
    typeof record.selectionToken === "string" &&
    typeof record.nextPath === "string" &&
    typeof record.exp === "number" &&
    Array.isArray(record.tenants) &&
    record.tenants.every(
      (item) =>
        item != null &&
        typeof item === "object" &&
        typeof (item as TenantChoice).slug === "string" &&
        typeof (item as TenantChoice).name === "string",
    )
  );
}

function isTransaction(value: unknown): value is OAuthTransaction {
  if (value == null || typeof value !== "object") return false;
  const record = value as Record<string, unknown>;
  return (
    typeof record.provider === "string" &&
    PROVIDERS.has(record.provider as OAuthProviderName) &&
    typeof record.state === "string" &&
    typeof record.codeVerifier === "string" &&
    typeof record.nonce === "string" &&
    typeof record.tenantSlug === "string" &&
    typeof record.redirectUri === "string" &&
    typeof record.nextPath === "string" &&
    typeof record.exp === "number"
  );
}
