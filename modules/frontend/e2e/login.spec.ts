import { expect, test } from "@playwright/test";

test.describe("login workbench", () => {
  test("login page shows brand and required fields", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "VetPharma Track" })).toBeVisible();
    await expect(page.getByLabel("Tenant slug")).toBeVisible();
    await expect(page.getByLabel("Email")).toBeVisible();
    await expect(page.getByLabel("Password")).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  });

  test("unauthenticated app routes redirect to login", async ({ page }) => {
    await page.goto("/catalog");
    await expect(page).toHaveURL(/\/login/);
  });

  test("failed login surfaces error panel without exposing token storage", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByLabel("Tenant slug").fill("missing-tenant");
    await page.getByLabel("Email").fill("nobody@example.com");
    await page.getByLabel("Password").fill("wrong-password");
    await page.getByRole("button", { name: "Sign in" }).click();

    // Without a live backend this may be LOGIN_FAILED / PROXY; with backend INVALID_CREDENTIALS.
    await expect(page.getByRole("alert")).toBeVisible({ timeout: 15_000 });

    const localToken = await page.evaluate(() => window.localStorage.getItem("access_token"));
    expect(localToken).toBeNull();
  });
});
