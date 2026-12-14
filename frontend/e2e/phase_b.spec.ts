import path from "path";
import { expect, test } from "@playwright/test";

const SCREENSHOT_DIR = path.resolve(__dirname, "../../docs/screenshots/phase_b");
const REF_CSV = path.resolve(__dirname, "../../data/reference/loan_reference.csv");
const CUR_STABLE_CSV = path.resolve(
  __dirname,
  "../../data/current/loan_current_stable.csv"
);
const CUR_QUALITY_FAIL_CSV = path.resolve(
  __dirname,
  "../../data/current/loan_current_quality_failure.csv"
);

test.describe("DriftLens Phase B Live Integration Workflows", () => {
  test("executes complete live model registry, demo, CSV upload, overview, navigation, and responsive workflows", async ({
    page,
  }) => {
    test.setTimeout(120_000);
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });
    page.on("pageerror", (err) => {
      consoleErrors.push(err.message);
    });

    const uniqueSuffix = Date.now().toString().slice(-6);
    const customModelId = `loan_e2e_${uniqueSuffix}`;

    // 1. Empty workspace verification
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.getByText("Observability Workspace")).toBeVisible();
    await expect(
      page.getByTestId("api-connection-indicator").first()
    ).toHaveAttribute("data-connectivity", "connected", { timeout: 15_000 });
    await expect(
      page.getByText("No monitoring runs recorded yet")
    ).toBeVisible();

    // 2. Navigate to /models and register a model
    await page.getByRole("link", { name: "Model Registry" }).first().click();
    await expect(
      page.getByRole("heading", { name: "Model Registry" })
    ).toBeVisible();

    await page.getByTestId("toggle-register-model").click();
    await page.getByLabel(/Model Name/i).fill(`Loan Risk E2E ${uniqueSuffix}`);
    await page.getByLabel(/Model ID/i).fill(customModelId);
    await page
      .getByLabel(/Description/i)
      .fill("Playwright E2E loan default monitoring model");
    await page.getByTestId("submit-register-model").click();

    await expect(
      page.getByRole("button", { name: new RegExp(customModelId) })
    ).toBeVisible();

    // Verify HTTP 409 conflict when registering duplicate model_id
    await page.getByTestId("toggle-register-model").click();
    await page.getByLabel(/Model Name/i).fill("Duplicate Model");
    await page.getByLabel(/Model ID/i).fill(customModelId);
    await page.getByTestId("submit-register-model").click();
    await expect(page.getByText(/HTTP 409/i)).toBeVisible();
    await page.getByRole("button", { name: "Cancel" }).click();

    // 3. Register model version 1.0.0 with DataContract
    await page.getByTestId("toggle-register-version").click();
    await page.getByLabel(/^Version \*/i).fill("1.0.0");
    await page
      .getByLabel(/Numerical Features/i)
      .fill(
        "age, income, loan_amount, credit_score, employment_years, debt_to_income"
      );
    await page
      .getByLabel(/Categorical Features/i)
      .fill("employment_type, loan_purpose");
    await page.getByLabel(/Probability Column/i).fill("probability");
    await page.getByLabel(/Prediction Column/i).fill("prediction");
    await page.getByLabel(/Ground-Truth Column/i).fill("actual");
    await page.getByLabel(/Record ID Col/i).fill("record_id");
    await page.getByLabel(/Timestamp Col/i).fill("timestamp");
    await page.getByTestId("submit-register-version").click();

    await expect(page.getByText(/Data Contract — Version 1\.0\.0/)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "models-registry.png"),
      fullPage: true,
    });

    // 4. Execute Flagship Demo 1: monitoring_performance_degradation
    await page
      .getByRole("link", { name: "New Monitoring Run" })
      .first()
      .click();
    await expect(
      page.getByRole("heading", { name: "New Monitoring Run" })
    ).toBeVisible();
    await expect(
      page.getByTestId("scenario-card-monitoring_performance_degradation")
    ).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "new-run-demo.png"),
      fullPage: true,
    });

    await page
      .getByTestId("scenario-card-monitoring_performance_degradation")
      .click();
    await page.getByRole("button", { name: /Run Demo Scenario/i }).click();

    await expect(page).toHaveURL(/\/runs\/.+/, { timeout: 30_000 });
    const degradedRunId = await page.getByTestId("report-run-id").textContent();
    expect(degradedRunId).toBeTruthy();

    // Verify flagship audited numbers in Run Report Workspace
    await expect(page.getByText("51.35%").first()).toBeVisible();
    await expect(page.getByText("-20.61 pp").first()).toBeVisible();
    await expect(page.getByText("0 / 8").first()).toBeVisible();
    await expect(page.getByText("0.4163").first()).toBeVisible();
    await expect(page.getByText("0.2985").first()).toBeVisible();
    await expect(page.getByText(/Confirmed HC failures: 50 \/ 147/)).toBeVisible();
    await expect(
      page.locator('[data-status="critical"]').first()
    ).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "run-report-critical.png"),
      fullPage: true,
    });

    // Verify 7 shared report sub-navigation tabs preserve the run ID
    await page.getByRole("link", { name: "Data Drift" }).last().click();
    await expect(page).toHaveURL(
      new RegExp(`/runs/${encodeURIComponent(degradedRunId!.trim())}/drift`)
    );
    await expect(page.getByRole("heading", { name: "Data Drift Explorer" })).toBeVisible();
    await page.getByRole("link", { name: "Overview" }).last().click();
    await expect(page).toHaveURL(
      new RegExp(`/runs/${encodeURIComponent(degradedRunId!.trim())}$`)
    );

    // 5. Execute Flagship Demo 2: slice_hidden_failure
    await page
      .getByRole("link", { name: "New Monitoring Run" })
      .first()
      .click();
    await page.getByTestId("scenario-card-slice_hidden_failure").click();
    await page.getByRole("button", { name: /Run Demo Scenario/i }).click();

    await expect(page).toHaveURL(/\/runs\/.+/, { timeout: 30_000 });
    await expect(
      page.locator('[data-status="action_required"]').first()
    ).toBeVisible();
    await expect(page.getByText("66.85%")).toBeVisible();

    // 6. Execute CSV Upload with custom registered model + loan_current_stable.csv
    await page
      .getByRole("link", { name: "New Monitoring Run" })
      .first()
      .click();
    await page.getByRole("tab", { name: /Upload CSV Datasets/i }).click();
    await page.getByLabel(/Target Model/i).selectOption(customModelId);
    await page.getByLabel(/Reference Dataset/i).setInputFiles(REF_CSV);
    await page.getByLabel(/Current Dataset/i).setInputFiles(CUR_STABLE_CSV);

    await expect(page.getByText("loan_reference.csv")).toBeVisible();
    await expect(page.getByText("loan_current_stable.csv")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "new-run-upload.png"),
      fullPage: true,
    });

    await page.getByRole("button", { name: /Execute Monitoring Run/i }).click();
    await expect(page).toHaveURL(/\/runs\/.+/, { timeout: 30_000 });
    await expect(page.getByText("5,000 / 2,000")).toBeVisible();

    // 7. Blocking Data Quality Failure via CSV Upload (HTTP 422)
    await page
      .getByRole("link", { name: "New Monitoring Run" })
      .first()
      .click();
    await page.getByRole("tab", { name: /Upload CSV Datasets/i }).click();
    await page.getByLabel(/Target Model/i).selectOption(customModelId);
    await page.getByLabel(/Reference Dataset/i).setInputFiles(REF_CSV);
    await page
      .getByLabel(/Current Dataset/i)
      .setInputFiles(CUR_QUALITY_FAIL_CSV);
    await page.getByRole("button", { name: /Execute Monitoring Run/i }).click();

    await expect(page.getByTestId("run-execution-error")).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByTestId("run-execution-error")).toContainText(
      /HTTP 422/i
    );

    // 8. Unlabeled monitoring scenario (current_unlabeled) preserves Unavailable without 0.00%
    await page.getByRole("tab", { name: /Synthetic Demo Lab/i }).click();
    await page.getByTestId("scenario-card-current_unlabeled").click();
    await page.getByRole("button", { name: /Run Demo Scenario/i }).click();

    await expect(page).toHaveURL(/\/runs\/.+/, { timeout: 30_000 });
    await expect(
      page.locator('[data-status="limited_visibility"]').first()
    ).toBeVisible();
    expect(await page.getByText("0.00%").count()).toBe(0);
    expect(await page.getByText("Unavailable").count()).toBeGreaterThanOrEqual(4);

    // 9. Switch back to degraded run via TopBar RunSelector & inspect Overview Dashboard (/)
    await page
      .getByLabel("Select monitoring run")
      .selectOption(degradedRunId!.trim());
    await expect(page).toHaveURL(
      new RegExp(`/runs/${encodeURIComponent(degradedRunId!.trim())}`)
    );
    await expect(page.getByText("51.35%").first()).toBeVisible();

    await page.getByRole("link", { name: "Overview" }).first().click();
    await expect(page).toHaveURL("/");
    await expect(page.getByText("51.35%").first()).toBeVisible();
    await expect(page.getByText("Recent Monitoring Runs")).toBeVisible();
    await expect(page.getByText("Evidence-Based Recommendations")).toBeVisible();

    // Reload persistence check
    await page.reload();
    await expect(page.getByText("51.35%").first()).toBeVisible();

    // Capture Dark + Light Overview screenshots at 1440px
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-active-dark.png"),
      fullPage: true,
    });
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-active-light.png"),
      fullPage: true,
    });
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).toHaveClass(/dark/);

    // 10. Unknown run ID returns actionable Not Found state
    await page.goto("/runs/nonexistent_run_999");
    await expect(
      page.getByText("Monitoring Run Not Found")
    ).toBeVisible();

    // 11 & 12. Responsive viewport checks (1440px, 1024px, 768px, 390px)
    await page.goto(`/runs/${encodeURIComponent(degradedRunId!.trim())}`);
    await expect(page.getByText("51.35%").first()).toBeVisible();

    for (const vp of [
      { width: 1440, height: 900 },
      { width: 1024, height: 768 },
      { width: 768, height: 1024 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(vp);
      const hasOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth
      );
      expect(hasOverflow).toBe(false);
    }

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "run-report-mobile.png"),
      fullPage: true,
    });

    // Note: expected HTTP 409/422 console messages from browser fetch diagnostics may be logged by Chromium; filter 409/422 network errors?
    // Wait: let's check if Chromium logs "Failed to load resource: the server responded with a status of 409/422" as console.error!
    const unexpectedErrors = consoleErrors.filter(
      (msg) =>
        !msg.includes("409") &&
        !msg.includes("422") &&
        !msg.includes("Failed to load resource")
    );
    expect(unexpectedErrors).toEqual([]);
  });
});
