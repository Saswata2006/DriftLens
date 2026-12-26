import fs from "fs";
import path from "path";
import { expect, test } from "@playwright/test";
import { csrfHeaders } from "./auth-utils";

const SCREENSHOT_DIR = path.resolve(__dirname, "../../docs/screenshots/phase_d");
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const REF_CSV = path.resolve(
  __dirname,
  "../../data/reference/loan_reference.csv"
);
const CUR_STABLE_CSV = path.resolve(
  __dirname,
  "../../data/current/loan_current_stable.csv"
);

async function runDemo(
  request: import("@playwright/test").APIRequestContext,
  scenarioName: string
): Promise<{ run_id: string; model_id: string; version_id: string }> {
  const res = await request.post(`${API_BASE}/api/v1/demo/runs`, {
    headers: await csrfHeaders(request, API_BASE),
    data: { scenario_name: scenarioName },
  });
  expect(res.status()).toBe(201);
  return (await res.json()) as {
    run_id: string;
    model_id: string;
    version_id: string;
  };
}

test.describe("DriftLens Phase D Historical Monitoring & Reliability Trends", () => {
  test("verifies live historical runs, charts, comparability safeguards, export, and responsive layouts", async ({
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

    // 1. Controlled synthetic monitoring sequence on demo_loan_default
    await runDemo(request, "monitoring_stable");
    const degraded = await runDemo(
      request,
      "monitoring_performance_degradation"
    );
    await runDemo(request, "slice_hidden_failure");
    const unlabeled = await runDemo(request, "current_unlabeled");
    await runDemo(request, "current_numerical_drift");
    await runDemo(request, "monitoring_miscalibration");

    // 2. Navigate to /history and verify rendered historical trends & runs
    await page.goto("/history");
    await expect(
      page.getByRole("heading", { name: "Run History" })
    ).toBeVisible();
    await expect(
      page.getByTestId("history-comparability-banner")
    ).toBeVisible();
    await expect(
      page.getByText(/Current label coverage varies substantially/i)
    ).toBeVisible();

    // Verify timestamp caveat & synthetic run caveat
    await expect(page.getByText(/Execution Time vs\. Observation Time/i)).toBeVisible();

    // Verify all 3 Plotly charts render SVGs cleanly
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await expect(
      page.locator('[data-testid="history-alert-chart"] .js-plotly-plot .main-svg').first()
    ).toBeVisible({ timeout: 10_000 });

    // Verify the history table reports the current policy's authoritative counts.
    const runsTable = page.getByTestId("history-runs-table");
    await expect(runsTable.getByText(degraded.run_id)).toBeVisible();
    await expect(runsTable.getByText(unlabeled.run_id)).toBeVisible();
    await expect(runsTable.getByText("51.35%").first()).toBeVisible();
    const degradedDetail = await request.get(
      `${API_BASE}/api/v1/runs/${encodeURIComponent(degraded.run_id)}`
    );
    expect(degradedDetail.status()).toBe(200);
    const degradedPayload = await degradedDetail.json();
    const counts = degradedPayload.report.alert_summary.counts_by_severity;
    const displayedCounts = `${counts.critical} / ${counts.high} / ${counts.warning} / ${counts.info}`;
    await expect(runsTable.getByText(displayedCounts).first()).toBeVisible();
    expect(degradedPayload.report.alert_summary.policy_version).toBe("evidence_v2");
    await expect(runsTable.getByText("Unavailable").first()).toBeVisible();

    // Capture Dark Overview & Panel Screenshots
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "history-overview-dark.png"),
      fullPage: true,
    });
    await page.getByTestId("history-performance-chart").screenshot({
      path: path.join(SCREENSHOT_DIR, "history-performance-trends.png"),
    });
    await page.getByTestId("history-alert-chart").screenshot({
      path: path.join(SCREENSHOT_DIR, "history-alert-trends.png"),
    });

    // Switch to Light theme and capture screenshot
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "history-overview-light.png"),
      fullPage: true,
    });
    await page.getByTestId("theme-toggle").click();
    await expect(page.locator("html")).toHaveClass(/dark/);

    // Test metric selectors cleanly
    await page
      .getByLabel("Select historical performance metric")
      .selectOption("f1_score");
    await expect(page.getByText("F1 Score Over Execution Time")).toBeVisible();
    await page
      .getByLabel("Select historical calibration or drift metric")
      .selectOption("drift_share");
    await expect(
      page.getByText("Input Drift Share Over Execution Time")
    ).toBeVisible();

    // 3. Test Sanitized JSON Report Export from History table
    const downloadPromise = page.waitForEvent("download");
    const rowActionBtn = page
      .locator("tr", { hasText: unlabeled.run_id })
      .getByRole("button", { name: "JSON" });
    await rowActionBtn.click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toBe(
      `driftlens-report-${unlabeled.model_id}-${unlabeled.version_id}-${unlabeled.run_id}.json`
    );
    const dlPath = await download.path();
    expect(dlPath).toBeTruthy();
    const exported = JSON.parse(fs.readFileSync(dlPath!, "utf-8")) as {
      run_id: string;
      schema_version: string;
      report: {
        model_monitoring: {
          current_performance: { accuracy: number | null };
        };
      };
    };
    expect(exported.run_id).toBe(unlabeled.run_id);
    expect(exported.schema_version).toBe("1.0.0");
    expect(exported.report.model_monitoring.current_performance.accuracy).toBeNull();

    // 4. Open historical degraded run report directly from table
    await page
      .getByRole("button", { name: `Open run ${degraded.run_id}` })
      .click();
    await expect(page).toHaveURL(
      new RegExp(`/runs/${encodeURIComponent(degraded.run_id)}$`)
    );
    await expect(page.getByText("51.35%").first()).toBeVisible();

    // 5. Register v2.0.0 with altered config & different reference dataset to trigger full comparability safeguards
    const modelRes = await request.get(
      `${API_BASE}/api/v1/models/${degraded.model_id}`
    );
    const modelData = (await modelRes.json()) as {
      versions: Array<{ data_contract: Record<string, unknown> }>;
    };
    const ver2Res = await request.post(
      `${API_BASE}/api/v1/models/${degraded.model_id}/versions`,
      {
        headers: await csrfHeaders(request, API_BASE),
        data: {
          version: `2.0.${Date.now().toString().slice(-3)}`,
          data_contract: modelData.versions[0].data_contract,
        },
      }
    );
    expect(ver2Res.status()).toBe(201);
    const ver2 = (await ver2Res.json()) as { version_id: string };

    // Modify reference CSV slightly (take first 100 rows) to create distinct reference fingerprint + altered config
    const refContent = fs
      .readFileSync(REF_CSV, "utf-8")
      .split("\n")
      .slice(0, 101)
      .join("\n");
    const curContent = fs.readFileSync(CUR_STABLE_CSV, "utf-8");

    const uploadRes = await request.post(`${API_BASE}/api/v1/runs`, {
      headers: await csrfHeaders(request, API_BASE),
      multipart: {
        version_id: ver2.version_id,
        reference_file: {
          name: "alt_ref.csv",
          mimeType: "text/csv",
          buffer: Buffer.from(refContent, "utf-8"),
        },
        current_file: {
          name: "cur_stable.csv",
          mimeType: "text/csv",
          buffer: Buffer.from(curContent, "utf-8"),
        },
        monitoring_config_json: JSON.stringify({
          high_confidence_threshold: 0.85,
        }),
      },
    });
    expect(uploadRes.status()).toBe(201);

    await page.goto("/history");
    await page.reload();
    // Switch Version filter to All versions so both v1.0.0 and v2.0.x are compared
    await page.getByLabel("Version (Server Filter)").selectOption("");
    await expect(
      page.getByTestId("history-comparability-banner")
    ).toContainText(/different model versions/i);
    await expect(
      page.getByTestId("history-comparability-banner")
    ).toContainText(/different reference dataset fingerprints/i);
    await expect(
      page.getByTestId("history-comparability-banner")
    ).toContainText(/different monitoring or drift configurations/i);
    await expect(
      page.getByTestId("history-comparability-banner")
    ).toContainText(/trend lines are disconnected/i);

    await page.getByTestId("history-comparability-banner").screenshot({
      path: path.join(SCREENSHOT_DIR, "history-comparability-warning.png"),
    });

    // 6. Responsive viewports check (1440, 1024, 768, 390)
    for (const vp of [
      { width: 1440, height: 900 },
      { width: 1024, height: 768 },
      { width: 768, height: 1024 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(vp);
      await page.waitForTimeout(200);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth
      );
      expect(overflow).toBe(false);
    }

    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "history-mobile.png"),
      fullPage: true,
    });

    const unexpectedErrors = consoleErrors.filter(
      (msg) => !msg.includes("Failed to load resource")
    );
    expect(unexpectedErrors).toEqual([]);
  });
});
