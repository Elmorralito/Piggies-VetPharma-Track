import assert from "node:assert/strict";
import { test } from "node:test";

import {
  isAllowedAuthorizationUrl,
  openOAuthTransaction,
  sealOAuthTransaction,
  statesMatch,
  type OAuthTransaction,
} from "./oauth-transaction.ts";

const SECRET = "oauth-state-secret-minimum-32-characters";

function sample(exp: number): OAuthTransaction {
  return {
    provider: "google",
    state: "state-value-with-enough-length-32",
    codeVerifier: "verifier-value-with-enough-length",
    nonce: "nonce-value-with-enough-length-32",
    tenantSlug: "north-barn",
    redirectUri: "http://127.0.0.1:3000/api/auth/oauth/google/callback",
    nextPath: "/catalog",
    exp,
  };
}

test("sealed transaction round-trips and rejects tampering, expiry, and state mismatch", () => {
  const now = 1_700_000_000;
  const sealed = sealOAuthTransaction(sample(now + 60), SECRET);
  const opened = openOAuthTransaction(sealed, SECRET, now);
  assert.ok(opened);
  assert.equal(opened?.tenantSlug, "north-barn");
  assert.equal(statesMatch(opened!.state, "state-value-with-enough-length-32"), true);
  assert.equal(statesMatch(opened!.state, "other-state-value-with-length-32"), false);

  const tampered = `${sealed.slice(0, -4)}aaaa`;
  assert.equal(openOAuthTransaction(tampered, SECRET, now), null);
  assert.equal(openOAuthTransaction(sealed, SECRET, now + 120), null);
  assert.equal(openOAuthTransaction(sealed, "wrong-secret-value-minimum-32-chars", now), null);
});

test("authorization urls are limited to the provider hosts and cannot carry a client secret", () => {
  assert.equal(
    isAllowedAuthorizationUrl(
      "google",
      "https://accounts.google.com/o/oauth2/v2/auth?client_id=abc&state=s",
    ),
    true,
  );
  assert.equal(
    isAllowedAuthorizationUrl(
      "github",
      "https://github.com/login/oauth/authorize?client_id=abc",
    ),
    true,
  );
  assert.equal(
    isAllowedAuthorizationUrl("google", "https://evil.example/o/oauth2/v2/auth"),
    false,
  );
  assert.equal(
    isAllowedAuthorizationUrl(
      "google",
      "https://accounts.google.com/o/oauth2/v2/auth?client_secret=nope",
    ),
    false,
  );
});
