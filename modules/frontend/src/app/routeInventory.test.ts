import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { describe, it } from "node:test";

// Removals fail; new pages and handlers pass. Refresh after review with
// UPDATE_ROUTE_INVENTORY=1 npm run test:unit
const APP_DIR = import.meta.dirname;
const SNAPSHOT = join(APP_DIR, "routeInventory.snapshot.json");
const ROUTE_FILES = new Set(["page.tsx", "route.ts"]);

function collectRouteFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return collectRouteFiles(path);
    return ROUTE_FILES.has(entry.name) ? [relative(APP_DIR, path).split(sep).join("/")] : [];
  });
}

describe("app route inventory", () => {
  it("keeps every page and route handler", () => {
    const current = collectRouteFiles(APP_DIR).sort();
    if (process.env.UPDATE_ROUTE_INVENTORY === "1") {
      writeFileSync(SNAPSHOT, `${JSON.stringify(current, null, 2)}\n`);
    }
    assert.ok(existsSync(SNAPSHOT), `missing route inventory at ${SNAPSHOT}`);
    const expected: string[] = JSON.parse(readFileSync(SNAPSHOT, "utf8"));
    const missing = expected.filter((file) => !current.includes(file));
    assert.deepEqual(missing, [], `pages or route handlers removed: ${missing.join(", ")}`);
  });

  it("keeps the /counts redirect to /insights/balance", () => {
    const config = readFileSync(join(APP_DIR, "..", "..", "next.config.ts"), "utf8");
    assert.match(config, /source:\s*["']\/counts["']/);
    assert.match(config, /destination:\s*["']\/insights\/balance["']/);
  });

  it("forces dynamic rendering in RootLayout so per-request CSP nonces are stamped on scripts", () => {
    const proxy = readFileSync(join(APP_DIR, "..", "proxy.ts"), "utf8");
    assert.match(proxy, /\bcreateAuthProxy\s*\(/, "expected proxy.ts to configure createAuthProxy");
    const layout = readFileSync(join(APP_DIR, "layout.tsx"), "utf8");
    assert.match(
      layout,
      /^export\s+const\s+dynamic\s*=\s*["']force-dynamic["'];?$/m,
      "RootLayout must opt into dynamic rendering when proxy.ts emits per-request CSP nonces",
    );
  });

  it("stamps x-nonce onto the inline script in /oidc/cognito-logout", () => {
    const logoutRoute = readFileSync(join(APP_DIR, "oidc", "cognito-logout", "route.ts"), "utf8");
    assert.match(logoutRoute, /headers\.get\(["']x-nonce["']\)/);
    assert.match(logoutRoute, /<script\$\{nonceAttr\}>/);
  });
});
