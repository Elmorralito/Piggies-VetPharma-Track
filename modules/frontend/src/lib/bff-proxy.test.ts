import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { createAppBffProxyHandler, resolveProxyTrustedOrigins } from "./bff-proxy.ts";
import { safeInternalPath, safePostLoginPath } from "./safe-path.ts";

describe("createAppBffProxyHandler", () => {
  it("preserves upstream 201 and 204 status codes and forwards Idempotency-Key", async () => {
    const seen: Array<{ url: string; method: string; key: string | null; auth: string | null }> = [];
    const handler = createAppBffProxyHandler({
      upstreamOrigin: "http://127.0.0.1:8000",
      sessionCookie: "vp_session",
      sessionCookieSecure: false,
      trustedOrigins: ["http://127.0.0.1:3000"],
      fetch: async (input, init) => {
        const headers = new Headers(init?.headers);
        seen.push({
          url: String(input),
          method: init?.method ?? "GET",
          key: headers.get("idempotency-key"),
          auth: headers.get("authorization"),
        });
        if (init?.method === "DELETE") {
          return new Response(null, { status: 204 });
        }
        return new Response(JSON.stringify({ id: "po-1" }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        });
      },
    });

    const postReq = new Request("http://127.0.0.1:3000/api/proxy/procurement/orders", {
      method: "POST",
      headers: {
        Cookie: "vp_session=tok-123",
        Origin: "http://127.0.0.1:3000",
        "Content-Type": "application/json",
        "Idempotency-Key": "11111111-2222-4333-8444-555555555555",
      },
      body: JSON.stringify({ supplier_id: "sup-1" }),
    });
    const postRes = await handler(postReq, { params: Promise.resolve({ path: ["procurement", "orders"] }) });
    assert.equal(postRes.status, 201);
    assert.deepEqual(await postRes.json(), { id: "po-1" });

    const delReq = new Request("http://127.0.0.1:3000/api/proxy/procurement/orders/po-1", {
      method: "DELETE",
      headers: {
        Cookie: "vp_session=tok-123",
        Origin: "http://127.0.0.1:3000",
        "Idempotency-Key": "11111111-2222-4333-8444-555555555556",
      },
    });
    const delRes = await handler(delReq, {
      params: Promise.resolve({ path: ["procurement", "orders", "po-1"] }),
    });
    assert.equal(delRes.status, 204);
    assert.equal(seen[0]?.auth, "Bearer tok-123");
    assert.equal(seen[0]?.key, "11111111-2222-4333-8444-555555555555");
    assert.equal(seen[1]?.key, "11111111-2222-4333-8444-555555555556");
  });

  it("streams binary bodies and preserves Content-Disposition", async () => {
    const payload = new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2d]); // %PDF-
    const handler = createAppBffProxyHandler({
      upstreamOrigin: "http://127.0.0.1:8000",
      sessionCookie: "vp_session",
      sessionCookieSecure: false,
      fetch: async () =>
        new Response(payload, {
          status: 200,
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="report.pdf"',
          },
        }),
    });

    const req = new Request("http://127.0.0.1:3000/api/proxy/insights/jobs/j1/artifact", {
      method: "GET",
      headers: { Cookie: "vp_session=tok-123" },
    });
    const res = await handler(req, {
      params: Promise.resolve({ path: ["insights", "jobs", "j1", "artifact"] }),
    });
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("content-type"), "application/pdf");
    assert.equal(res.headers.get("content-disposition"), 'attachment; filename="report.pdf"');
    const bytes = new Uint8Array(await res.arrayBuffer());
    assert.deepEqual(bytes, payload);
  });

  it("rejects unsafe requests without Idempotency-Key and blocks disallowed prefixes", async () => {
    const handler = createAppBffProxyHandler({
      upstreamOrigin: "http://127.0.0.1:8000",
      sessionCookie: "vp_session",
      sessionCookieSecure: false,
      trustedOrigins: ["http://127.0.0.1:3000"],
      fetch: async () => {
        throw new Error("upstream must not be called");
      },
    });

    const missingKeyReq = new Request("http://127.0.0.1:3000/api/proxy/items", {
      method: "POST",
      headers: {
        Cookie: "vp_session=tok-123",
        Origin: "http://127.0.0.1:3000",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ name: "Feed" }),
    });
    const missingKeyRes = await handler(missingKeyReq, {
      params: Promise.resolve({ path: ["items"] }),
    });
    assert.equal(missingKeyRes.status, 400);
    const missingKeyBody = (await missingKeyRes.json()) as { error: { error_code: string } };
    assert.equal(missingKeyBody.error.error_code, "IDEMPOTENCY_KEY_REQUIRED");

    const blockedReq = new Request("http://127.0.0.1:3000/api/proxy/internal-debug/dump", {
      method: "GET",
      headers: { Cookie: "vp_session=tok-123" },
    });
    const blockedRes = await handler(blockedReq, {
      params: Promise.resolve({ path: ["internal-debug", "dump"] }),
    });
    assert.equal(blockedRes.status, 404);
  });

  it("rejects cross-site CSRF origins with 403 and oversized bodies with 413", async () => {
    const handler = createAppBffProxyHandler({
      upstreamOrigin: "http://127.0.0.1:8000",
      sessionCookie: "vp_session",
      sessionCookieSecure: false,
      trustedOrigins: ["http://127.0.0.1:3000"],
      fetch: async () => {
        throw new Error("upstream must not be called");
      },
    });

    const csrfReq = new Request("http://127.0.0.1:3000/api/proxy/items", {
      method: "POST",
      headers: {
        Cookie: "vp_session=tok-123",
        Origin: "https://evil.example",
        "Content-Type": "application/json",
        "Idempotency-Key": "11111111-2222-4333-8444-555555555557",
      },
      body: JSON.stringify({ name: "Feed" }),
    });
    const csrfRes = await handler(csrfReq, {
      params: Promise.resolve({ path: ["items"] }),
    });
    assert.equal(csrfRes.status, 403);

    const oversizedReq = new Request("http://127.0.0.1:3000/api/proxy/items", {
      method: "POST",
      headers: {
        Cookie: "vp_session=tok-123",
        Origin: "http://127.0.0.1:3000",
        "Content-Type": "application/json",
        "Idempotency-Key": "11111111-2222-4333-8444-555555555558",
      },
      body: JSON.stringify({ pad: "x".repeat(1_050_000) }),
    });
    const oversizedRes = await handler(oversizedReq, {
      params: Promise.resolve({ path: ["items"] }),
    });
    assert.equal(oversizedRes.status, 413);
  });

  it("allows >1 MiB payloads only on receipt/attachment upload routes up to 15 MiB", async () => {
    const handler = createAppBffProxyHandler({
      upstreamOrigin: "http://127.0.0.1:8000",
      sessionCookie: "vp_session",
      sessionCookieSecure: false,
      trustedOrigins: ["http://127.0.0.1:3000"],
      fetch: async () =>
        new Response(JSON.stringify({ ok: true }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        }),
    });

    const mediumPayload = JSON.stringify({
      filename: "invoice.pdf",
      content_base64: "A".repeat(1_500_000),
    });

    const poRes = await handler(
      new Request("http://127.0.0.1:3000/api/proxy/procurement/purchase-orders/po-1/attachments", {
        method: "POST",
        headers: {
          Cookie: "vp_session=tok-123",
          Origin: "http://127.0.0.1:3000",
          "Content-Type": "application/json",
          "Idempotency-Key": "11111111-2222-4333-8444-555555555559",
        },
        body: mediumPayload,
      }),
      { params: Promise.resolve({ path: ["procurement", "purchase-orders", "po-1", "attachments"] }) },
    );
    assert.equal(poRes.status, 201);

    const receiptRes = await handler(
      new Request("http://127.0.0.1:3000/api/proxy/procurement/receipt-imports/ri-1/document", {
        method: "PUT",
        headers: {
          Cookie: "vp_session=tok-123",
          Origin: "http://127.0.0.1:3000",
          "Content-Type": "application/json",
          "Idempotency-Key": "11111111-2222-4333-8444-555555555560",
        },
        body: mediumPayload,
      }),
      { params: Promise.resolve({ path: ["procurement", "receipt-imports", "ri-1", "document"] }) },
    );
    assert.equal(receiptRes.status, 201);

    const tooLargeRes = await handler(
      new Request("http://127.0.0.1:3000/api/proxy/procurement/purchase-orders/po-1/attachments", {
        method: "POST",
        headers: {
          Cookie: "vp_session=tok-123",
          Origin: "http://127.0.0.1:3000",
          "Content-Type": "application/json",
          "Idempotency-Key": "11111111-2222-4333-8444-555555555561",
        },
        body: JSON.stringify({ content_base64: "A".repeat(16 * 1024 * 1024) }),
      }),
      { params: Promise.resolve({ path: ["procurement", "purchase-orders", "po-1", "attachments"] }) },
    );
    assert.equal(tooLargeRes.status, 413);
  });

  it("clears vp_session only on SESSION_END_CODES 401 responses", async () => {
    const makeHandler = (errorCode: string) =>
      createAppBffProxyHandler({
        upstreamOrigin: "http://127.0.0.1:8000",
        sessionCookie: "vp_session",
        sessionCookieSecure: true,
        fetch: async () =>
          new Response(
            JSON.stringify({ error: { error_code: errorCode, message: "auth error" } }),
            { status: 401, headers: { "Content-Type": "application/json" } },
          ),
      });

    const expiredRes = await makeHandler("TOKEN_EXPIRED")(
      new Request("http://127.0.0.1:3000/api/proxy/items", {
        headers: { Cookie: "vp_session=tok-123" },
      }),
      { params: Promise.resolve({ path: ["items"] }) },
    );
    assert.equal(expiredRes.status, 401);
    const setCookie = expiredRes.headers.get("set-cookie") ?? "";
    assert.match(setCookie, /vp_session=;/);
    assert.match(setCookie, /Max-Age=0/);
    assert.match(setCookie, /Secure/);

    const other401Res = await makeHandler("UNAUTHORIZED")(
      new Request("http://127.0.0.1:3000/api/proxy/items", {
        headers: { Cookie: "vp_session=tok-123" },
      }),
      { params: Promise.resolve({ path: ["items"] }) },
    );
    assert.equal(other401Res.status, 401);
    assert.equal(other401Res.headers.get("set-cookie"), null);
  });
});

describe("resolveProxyTrustedOrigins & safe-path", () => {
  it("resolves https public origin and loopback dev origins", () => {
    const prod = resolveProxyTrustedOrigins("https://app.example.com/", "production");
    assert.deepEqual(prod, ["https://app.example.com"]);
    const dev = resolveProxyTrustedOrigins("http://localhost:3000", "development");
    assert.ok(dev.includes("http://localhost:3000"));
    assert.ok(dev.includes("http://127.0.0.1:3000"));
  });

  it("blocks protocol-relative, api, and login redirect targets", () => {
    assert.equal(safeInternalPath("/items?tab=1"), "/items?tab=1");
    assert.equal(safeInternalPath("//evil.example"), "/");
    assert.equal(safePostLoginPath("/api/proxy/items"), "/");
    assert.equal(safePostLoginPath("/login"), "/");
    assert.equal(safePostLoginPath("/insights/balance"), "/insights/balance");
  });
});
