import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

test.use({ storageState: { cookies: [], origins: [] } });

test("guards the workspace and API, then signs in and out accessibly", async ({ page, request }) => {
  const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
  const unauthenticated = await request.get(`${apiBase}/api/v1/models`);
  expect(unauthenticated.status()).toBe(401);

  await page.goto("/runs/new");
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Owner sign in" })).toBeVisible();
  const violations = await new AxeBuilder({ page }).analyze();
  expect(violations.violations).toEqual([]);

  await page.getByLabel("Username").fill(process.env.DRIFTLENS_OWNER_USERNAME ?? "");
  await page.getByLabel("Password").fill("invalid-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Sign in failed." })).toHaveText(
    "Sign in failed."
  );

  await page.getByLabel("Password").fill(process.env.PLAYWRIGHT_OWNER_PASSWORD ?? "");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByText("Observability Workspace")).toBeVisible();
  expect(
    (
      await page.context().request.post(`${apiBase}/api/v1/models`, {
        data: { name: "blocked-without-csrf" },
      })
    ).status()
  ).toBe(403);
  expect(
    (
      await page.context().request.get(`${apiBase}/api/v1/models`, {
        headers: { Origin: "https://evil.example" },
      })
    ).status()
  ).toBe(403);
  await page.reload();
  await expect(page.getByText("Observability Workspace")).toBeVisible();
  await page.goto("/history");
  await expect(page).toHaveURL("/history");
  expect(await page.evaluate(() => document.cookie)).not.toContain("driftlens_session");
  expect(await page.evaluate(() => JSON.stringify(window.localStorage))).not.toContain("driftlens_session");
  expect(page.url()).not.toContain("driftlens_session");
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/history");
  await expect(page).toHaveURL(/\/login$/);
  expect((await request.get(`${apiBase}/api/v1/models`)).status()).toBe(401);
});

test("invalid session fails closed and redirects stay relative", async ({ page, request }) => {
  await page.context().addCookies([
    { name: "driftlens_session", value: "invalid-session", domain: "127.0.0.1", path: "/" },
  ]);
  await page.goto("/models");
  await expect(page).toHaveURL(/\/login$/);
  const redirected = await request.get("/models", {
    headers: { Host: "evil.example" },
    maxRedirects: 0,
  });
  expect(redirected.status()).toBe(307);
  expect(redirected.headers()["location"]).toBe("http://127.0.0.1:3000/login");
});
