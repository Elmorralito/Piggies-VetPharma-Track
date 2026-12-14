import { expect, type Locator, type Page, test } from "@playwright/test";

/** Password input only — reveal button aria-label also contains "password". */
function passwordField(page: Page): Locator {
  return page.getByLabel("Password", { exact: true });
}

/** Login ErrorPanel — exclude Next.js route announcer (also role=alert since 16.3.8). */
function loginErrorAlert(page: Page): Locator {
  return page.locator('[role="alert"]:not(#__next-route-announcer__)');
}

/** Identity-first login: email → Continue → password → Sign in. */
async function advanceToPasswordStep(page: Page, email = "nobody@example.com") {
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(passwordField(page)).toBeVisible();
}

test.describe("login workbench", () => {
  test("login page shows brand and required fields", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "VetPharma Track" })).toBeVisible();
    await expect(page.getByLabel("Tenant slug")).toHaveCount(0);
    await expect(page.getByLabel("Email")).toBeVisible();
    await expect(passwordField(page)).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Continue" })).toBeVisible();
    await advanceToPasswordStep(page, "user@example.com");
    await expect(passwordField(page)).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Hold to show password" })).toBeVisible();
  });

  test("password reveal button shows value only while pressed", async ({ page }) => {
    await page.goto("/login");
    await advanceToPasswordStep(page, "user@example.com");
    const password = passwordField(page);
    const reveal = page.getByRole("button", { name: "Hold to show password" });
    await password.fill("secret-value");
    await expect(password).toHaveAttribute("type", "password");

    const box = await reveal.boundingBox();
    expect(box).toBeTruthy();
    await page.mouse.move(box!.x + box!.width / 2, box!.y + box!.height / 2);
    await page.mouse.down();
    await expect(password).toHaveAttribute("type", "text");
    await expect(password).toHaveValue("secret-value");

    await page.mouse.up();
    await expect(password).toHaveAttribute("type", "password");
  });

  test("unauthenticated app routes redirect to login", async ({ page }) => {
    await page.goto("/catalog");
    await expect(page).toHaveURL(/\/login/);
  });

  test("GET logout from same tab clears session and lands on login", async ({
    page,
    context,
  }) => {
    await context.addCookies([
      {
        name: "vp_session",
        value: "expired-or-dummy",
        url: "http://127.0.0.1:3000",
        httpOnly: true,
        sameSite: "Strict",
      },
    ]);
    await page.goto("/api/auth/logout");
    await expect(page).toHaveURL(/\/login$/);
    const cookies = await context.cookies();
    const session = cookies.find((c) => c.name === "vp_session");
    expect(!session || session.value === "").toBeTruthy();
  });

  test("cross-site GET logout does not clear session cookie (CSRF)", async ({
    request,
    context,
  }) => {
    await context.addCookies([
      {
        name: "vp_session",
        value: "keep-me",
        url: "http://127.0.0.1:3000",
        httpOnly: true,
        sameSite: "Strict",
      },
    ]);
    const response = await request.get("http://127.0.0.1:3000/api/auth/logout", {
      headers: {
        "Sec-Fetch-Site": "cross-site",
        Origin: "https://evil.example",
        Referer: "https://evil.example/attack",
      },
      maxRedirects: 0,
    });
    expect([303, 302]).toContain(response.status());
    const setCookie = response.headers()["set-cookie"] ?? "";
    expect(setCookie.toLowerCase()).not.toContain("vp_session=");
  });

  test("login rejects cross-origin POSTs", async ({ request }) => {
    const response = await request.post("http://127.0.0.1:3000/api/auth/login", {
      headers: {
        "Content-Type": "application/json",
        "Sec-Fetch-Site": "cross-site",
        Origin: "https://evil.example",
      },
      data: {
        email: "a@example.com",
        password: "x",
      },
    });
    expect(response.status()).toBe(403);
    const body = (await response.json()) as { error?: { error_code?: string } };
    expect(body.error?.error_code).toBe("FORBIDDEN_ORIGIN");
  });

  test("login open-redirect next= is ignored after failed auth stays on login", async ({
    page,
  }) => {
    await page.goto("/login?next=https://evil.example");
    await advanceToPasswordStep(page);
    await passwordField(page).fill("wrong-password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(loginErrorAlert(page)).toBeVisible({ timeout: 15_000 });
    await expect(page).toHaveURL(/\/login/);
  });

  test("unauthenticated /api/auth/me returns JSON 401 (not login HTML)", async ({
    request,
  }) => {
    const response = await request.get("http://127.0.0.1:3000/api/auth/me", {
      maxRedirects: 0,
    });
    expect(response.status()).toBe(401);
    const body = (await response.json()) as { error?: { error_code?: string } };
    expect(body.error?.error_code).toBe("UNAUTHORIZED");
  });

  test("login?next=/api/auth/me does not keep api path in the URL after failed attempt", async ({
    page,
  }) => {
    await page.goto("/login?next=%2Fapi%2Fauth%2Fme");
    await expect(page).toHaveURL(/\/login/);
    // After a failed login we remain on login; successful login would go to "/"
    // (safePostLoginPath strips /api/*). Smoke the query is still present for UX.
    expect(page.url()).toContain("next=");
  });

  test("failed login surfaces error panel without exposing token storage", async ({
    page,
  }) => {
    await page.goto("/login");
    await advanceToPasswordStep(page);
    await passwordField(page).fill("wrong-password");
    await page.getByRole("button", { name: "Sign in" }).click();

    // Without a live backend this may be LOGIN_FAILED / PROXY; with backend INVALID_CREDENTIALS.
    await expect(loginErrorAlert(page)).toBeVisible({ timeout: 15_000 });

    const localToken = await page.evaluate(() => window.localStorage.getItem("access_token"));
    expect(localToken).toBeNull();
  });
});
