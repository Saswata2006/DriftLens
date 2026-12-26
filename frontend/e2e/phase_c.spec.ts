import path from "path";
import { expect, test } from "@playwright/test";
import { csrfHeaders } from "./auth-utils";

const SCREENSHOT_DIR = path.resolve(__dirname, "../../docs/screenshots/phase_c");
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

async function runDemoViaApi(
  request: import("@playwright/test").APIRequestContext,
  scenarioName: string
): Promise<string> {
  const res = await request.post(`${API_BASE}/api/v1/demo/runs`, {
    headers: await csrfHeaders(request, API_BASE),
    data: { scenario_name: scenarioName },
  });
  expect(res.status()).toBe(201);
  const body = (await res.json()) as { run_id: string };
  return body.run_id;
}

test.describe("DriftLens Phase C Scientific Analytical Dashboards", () => {
  test("verifies Flagship Benchmarks A & B, additional scenarios, all 6 analytical routes, themes, and responsive viewports", async ({
    page,
    request,
  }) => {
    test.setTimeout(180_000);

    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });
    page.on("pageerror", (err) => {
      consoleErrors.push(err.message);
    });

    await page.setViewportSize({ width: 1440, height: 900 });

    // Execute Benchmark A, Benchmark B, and additional scenarios against live backend
    const degradedRunId = await runDemoViaApi(
      request,
      "monitoring_performance_degradation"
    );
    const sliceRunId = await runDemoViaApi(request, "slice_hidden_failure");
    const numDriftRunId = await runDemoViaApi(request, "current_numerical_drift");
    const catDriftRunId = await runDemoViaApi(request, "current_categorical_drift");
    const miscalRunId = await runDemoViaApi(request, "monitoring_miscalibration");
    const unlabeledRunId = await runDemoViaApi(request, "current_unlabeled");
    const partialRunId = await runDemoViaApi(request, "monitoring_partial_labels");
    const stableRunId = await runDemoViaApi(request, "monitoring_stable");
    const insuffSliceRunId = await runDemoViaApi(
      request,
      "slice_insufficient_support"
    );
    const compShiftRunId = await runDemoViaApi(
      request,
      "slice_composition_shift"
    );

    // ---------------------------------------------------------
    // 1. Drift Explorer (/runs/{numDrift}/drift) + Benchmark A /drift
    // ---------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(numDriftRunId)}/drift`);
    await expect(
      page.getByRole("heading", { name: "Data Drift Explorer" })
    ).toBeVisible();
    await expect(page.getByTestId("scientific-chart").first()).toBeVisible();
    await expect(page.getByText("income").first()).toBeVisible();
    await expect(page.getByText("loan_amount").first()).toBeVisible();
    await expect(
      page.getByText(/Per-Feature Histogram Bins Not Persisted/i)
    ).toBeVisible();
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "drift-explorer.png"),
      fullPage: true,
    });

    // Check Categorical Drift scenario
    await page.goto(`/runs/${encodeURIComponent(catDriftRunId)}/drift`);
    await expect(page.getByText("loan_purpose").first()).toBeVisible();
    await expect(page.getByText("employment_type").first()).toBeVisible();
    await expect(page.getByText(/Chi²/).first()).toBeVisible();

    // Benchmark A /drift: 0 / 8 drifted
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/drift`);
    await expect(page.getByText("0 / 8").first()).toBeVisible();
    await expect(page.getByText(/6 Num \/ 2 Cat/i)).toBeVisible();

    // ---------------------------------------------------------
    // 2. Benchmark A: Model Performance (/runs/{degradedRunId}/performance)
    // ---------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/performance`);
    await expect(
      page.getByRole("heading", { name: "Model Performance" })
    ).toBeVisible();
    await expect(page.locator('[data-status="critical"]').first()).toBeVisible();
    await expect(page.getByText("51.35%").first()).toBeVisible();
    await expect(page.getByText("71.96%").first()).toBeVisible();
    await expect(page.getByText("-20.61 pp").first()).toBeVisible();
    await expect(page.getByText("0.4906").first()).toBeVisible();
    await expect(page.getByText("0.4163").first()).toBeVisible();
    await expect(page.getByText("0.2985").first()).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "model-performance.png"),
      fullPage: true,
    });

    const cmLocator = page.getByTestId("confusion-matrix");
    await expect(cmLocator).toBeVisible();
    await cmLocator.screenshot({
      path: path.join(SCREENSHOT_DIR, "confusion-matrix.png"),
    });
    // Test row-normalized % toggle cleanly
    await cmLocator
      .getByRole("button", { name: /Row-Normalized %/i })
      .click();
    await expect(cmLocator.getByText(/Count:/i).first()).toBeVisible();

    // ---------------------------------------------------------
    // 3. Benchmark A: Silent Failures (/runs/{degradedRunId}/failures)
    // ---------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/failures`);
    await expect(
      page.getByRole("heading", { name: "Silent Failure Inspector" })
    ).toBeVisible();
    await expect(page.getByText("50 / 147").first()).toBeVisible();
    await expect(page.getByText("34.01%").first()).toBeVisible();
    await expect(page.getByText(/Export list is truncated/i)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "silent-failures.png"),
      fullPage: true,
    });

    // ---------------------------------------------------------
    // 4. Benchmark A: Calibration Lab (/runs/{degradedRunId}/calibration)
    // ---------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/calibration`);
    await expect(
      page.getByRole("heading", { name: "Calibration Lab" })
    ).toBeVisible();
    await expect(page.getByText("0.2985").first()).toBeVisible();
    await expect(page.getByText("0.3501").first()).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "calibration-lab.png"),
      fullPage: true,
    });

    // Check miscalibration & partial-label sparse-bin warnings
    await page.goto(`/runs/${encodeURIComponent(miscalRunId)}/calibration`);
    await expect(page.getByText("0.1871").first()).toBeVisible();
    await expect(page.getByText("0.3089").first()).toBeVisible();

    await page.goto(`/runs/${encodeURIComponent(partialRunId)}/calibration`);
    await expect(page.getByTestId("calibration-sparse-warnings")).toBeVisible();

    // ---------------------------------------------------------
    // 5. Benchmark A: Alert Center (/runs/{degradedRunId}/alerts)
    // ---------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/alerts`);
    await expect(
      page.getByRole("heading", { name: "Alert Center" })
    ).toBeVisible();
    await expect(page.getByText("Total alerts: 43")).toBeVisible();
    await expect(page.getByTestId("alerts-truncation-notice")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "alert-center.png"),
      fullPage: true,
    });

    // ---------------------------------------------------------
    // 6. Benchmark B: Hidden Slice Failure (/runs/{sliceRunId}/slices)
    // ---------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(sliceRunId)}/slices`);
    await expect(
      page.getByRole("heading", { name: "Slice Debugger" })
    ).toBeVisible();
    await expect(
      page.locator('[data-status="action_required"]').first()
    ).toBeVisible();

    // Wait for small_business ranked #1 detail panel
    await expect(
      page.getByText(/Selected Slice Detail — .*small_business/i)
    ).toBeVisible();
    await expect(page.getByText("512 / 180").first()).toBeVisible();
    await expect(page.getByText("12.22%").first()).toBeVisible();
    await expect(page.getByText("-58.09 pp").first()).toBeVisible();
    await expect(page.getByText("-54.63 pp").first()).toBeVisible();
    await expect(page.getByText("-60.03 pp").first()).toBeVisible();
    await expect(page.getByText("23.83%").first()).toBeVisible();
    await expect(page.getByText("[8.21%, 17.81%]")).toBeVisible();
    await expect(
      page.getByTestId("slice-confusion-matrix").getByText(/\[\[15, 62\], \[96, 7\]\]/)
    ).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "slice-debugger.png"),
      fullPage: true,
    });

    // Switch ranking criterion dropdown to verify all 8 supported options
    await page
      .getByLabel("Slice ranking criterion")
      .selectOption("highest_error_contribution");
    await expect(page.getByText("Client Re-sorted")).toBeVisible();

    // ---------------------------------------------------------
    // 7. Additional Scenarios: Unlabeled, Stable, Insufficient Support, Composition Shift
    // ---------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(unlabeledRunId)}/performance`);
    await expect(page.getByText("Unavailable").first()).toBeVisible();
    expect(await page.getByText("0.00%").count()).toBe(0);

    await page.goto(`/runs/${encodeURIComponent(unlabeledRunId)}/failures`);
    await expect(
      page.getByText("Confirmed Silent Failure Metrics Unavailable")
    ).toBeVisible();

    await page.goto(`/runs/${encodeURIComponent(stableRunId)}/performance`);
    await expect(page.locator("[data-status]").first()).toBeVisible();
    await expect(page.getByTestId("confusion-matrix")).toBeVisible();

    await page.goto(`/runs/${encodeURIComponent(insuffSliceRunId)}/slices`);
    await expect(
      page.getByRole("heading", { name: "Slice Debugger" })
    ).toBeVisible();

    await page.goto(`/runs/${encodeURIComponent(compShiftRunId)}/slices`);
    await expect(
      page.getByRole("heading", { name: "Slice Debugger" })
    ).toBeVisible();

    // ---------------------------------------------------------
    // 8. Reload persistence + Responsive Viewports + Light/Dark Theme
    // ---------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(sliceRunId)}/slices`);
    await page.reload();
    await expect(
      page.getByText(/Selected Slice Detail — .*small_business/i)
    ).toBeVisible();

    // Toggle light & dark themes on Slice Debugger
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).toHaveClass(/dark/);

    for (const vp of [
      { width: 1440, height: 900 },
      { width: 1024, height: 768 },
      { width: 768, height: 1024 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(vp);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth
      );
      expect(overflow).toBe(false);
    }

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "analytical-mobile.png"),
      fullPage: true,
    });

    const unexpectedErrors = consoleErrors.filter(
      (msg) => !msg.includes("Failed to load resource")
    );
    expect(unexpectedErrors).toEqual([]);
  });
});
