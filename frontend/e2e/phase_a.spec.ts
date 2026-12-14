import path from "path";
import { expect, test } from "@playwright/test";

const SCREENSHOT_DIR = path.resolve(__dirname, "../../docs/screenshots/phase_a");

test.describe("DriftLens Phase A Shell & Overview", () => {
  test("verifies live API connectivity, themes, responsive viewports, and navigation", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });
    page.on("pageerror", (err) => {
      consoleErrors.push(err.message);
    });

    // 1. 1440px Desktop Dark
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.getByText("Observability Workspace")).toBeVisible();

    const indicator = page.getByTestId("api-connection-indicator").first();
    await expect(indicator).toHaveAttribute("data-connectivity", "connected", {
      timeout: 15_000,
    });

    const overflow1440 = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(overflow1440).toBe(false);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-desktop-dark.png"),
      fullPage: true,
    });

    // 2. Toggle to Light theme at 1440px
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-desktop-light.png"),
      fullPage: true,
    });

    // Switch back to Dark theme
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).toHaveClass(/dark/);

    // 3. 1024px Small Desktop
    await page.setViewportSize({ width: 1024, height: 768 });
    const overflow1024 = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(overflow1024).toBe(false);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-small-desktop.png"),
      fullPage: true,
    });

    // 4. 768px Tablet
    await page.setViewportSize({ width: 768, height: 1024 });
    const overflow768 = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(overflow768).toBe(false);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-tablet.png"),
      fullPage: true,
    });

    // 5. 390px Mobile + accessible drawer + Escape close
    await page.setViewportSize({ width: 390, height: 844 });
    const overflow390 = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    expect(overflow390).toBe(false);

    await page.getByTestId("mobile-menu-button").click();
    await expect(page.getByRole("dialog", { name: "Mobile navigation" })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-mobile-drawer.png"),
      fullPage: true,
    });

    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog", { name: "Mobile navigation" })).toBeHidden();

    // 6. Navigate to Model Registry on desktop
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.getByRole("link", { name: "Model Registry" }).first().click();
    await expect(page.getByRole("heading", { name: "Model Registry" })).toBeVisible();

    expect(consoleErrors).toEqual([]);
  });
});
