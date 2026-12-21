import fs from "fs";
import path from "path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { csrfHeaders } from "./auth-utils";

const SCREENSHOT_DIR = path.resolve(__dirname, "../../docs/screenshots/phase_e");
const MATRIX_DIR = path.resolve(__dirname, "../test-results/phase_e_matrix");
const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

const REF_CSV = path.resolve(__dirname, "../../data/reference/loan_reference.csv");
const CUR_STABLE_CSV = path.resolve(
  __dirname,
  "../../data/current/loan_current_stable.csv"
);
const CUR_DEGRADED_CSV = path.resolve(
  __dirname,
  "../../data/current/loan_monitoring_performance_degradation.csv"
);
const CUR_QUALITY_FAIL_CSV = path.resolve(
  __dirname,
  "../../data/current/loan_current_quality_failure.csv"
);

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

async function ensureTheme(page: Page, theme: "dark" | "light") {
  await page.waitForFunction(() => {
    const stored = window.localStorage.getItem("driftlens-theme");
    const expectedDark = stored !== "light";
    const toggle = document.querySelector('[data-testid="theme-toggle"]');
    const expectedLabel = expectedDark
      ? "Switch to light theme"
      : "Switch to dark theme";
    return (
      document.documentElement.classList.contains("dark") === expectedDark &&
      toggle?.getAttribute("aria-label") === expectedLabel
    );
  });

  const wantLabel =
    theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
  const toggle = page.getByTestId("theme-toggle");
  if ((await toggle.getAttribute("aria-label")) !== wantLabel) {
    await toggle.click();
  }
  await expect(toggle).toHaveAttribute("aria-label", wantLabel);
  const nowDark = await page.evaluate(() =>
    document.documentElement.classList.contains("dark")
  );
  expect(nowDark).toBe(theme === "dark");
}

test.describe("DriftLens Day 6 Phase E: Integrated QA, Accessibility, Matrix & Benchmarks", () => {
  test("verifies Journeys A-D, Custom HC 0.85, Benchmarks A & B, Export Privacy, Axe WCAG 2.2 AA, 88-check Matrix & Lazy Loading", async ({
    page,
    request,
  }) => {
    test.setTimeout(360_000);
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
    fs.mkdirSync(MATRIX_DIR, { recursive: true });

    const consoleErrors: string[] = [];
    const requestedUrls: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        consoleErrors.push(msg.text());
      }
    });
    page.on("pageerror", (err) => {
      consoleErrors.push(err.message);
    });
    page.on("request", (req) => {
      requestedUrls.push(req.url());
    });

    const uniqueSuffix = Date.now().toString().slice(-6);
    const customModelId = `qa_loan_${uniqueSuffix}`;

    // ------------------------------------------------------------------
    // 1. Performance / Lazy-loading audit on initial `/` workspace load
    // ------------------------------------------------------------------
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Observability Workspace" })
    ).toBeVisible();
    await expect(
      page.getByTestId("api-connection-indicator").first()
    ).toHaveAttribute("data-connectivity", "connected", { timeout: 15_000 });

    // Confirm Plotly bundle chunk is NOT loaded before visiting a chart view
    const plotlyOnLanding = requestedUrls.filter((u) =>
      u.toLowerCase().includes("plotly")
    );
    expect(plotlyOnLanding).toEqual([]);

    // Confirm no raw uncaught error and count initial API calls (expected <= 6: health, ready, models, runs)
    const initialApiCalls = requestedUrls.filter((u) =>
      u.startsWith(API_BASE)
    );
    expect(initialApiCalls.length).toBeLessThanOrEqual(8);

    // ------------------------------------------------------------------
    // 2. Journey A: Empty Workspace -> Register Model + 409 -> Version -> CSV Upload + Custom 0.85 HC + 422 Quality Error
    // ------------------------------------------------------------------
    await page.getByRole("link", { name: "Model Registry" }).first().click();
    await expect(
      page.getByRole("heading", { name: "Model Registry" })
    ).toBeVisible();

    await page.getByTestId("toggle-register-model").click();
    await page.getByLabel(/Model Name/i).fill(`QA Loan Risk ${uniqueSuffix}`);
    await page.getByLabel(/Model Identifier \(optional\)/i).fill(customModelId);
    await page
      .getByLabel(/Description/i)
      .fill("Phase E QA binary classification monitoring contract");
    await page.getByTestId("submit-register-model").click();
    await expect(
      page.getByRole("button", { name: new RegExp(customModelId) })
    ).toBeVisible();

    // Verify HTTP 409 conflict on duplicate model registration
    await page.getByTestId("toggle-register-model").click();
    await page.getByLabel(/Model Name/i).fill("Duplicate QA Model");
    await page.getByLabel(/Model Identifier \(optional\)/i).fill(customModelId);
    await page.getByTestId("submit-register-model").click();
    await expect(page.getByText(/HTTP 409|already exists/i).first()).toBeVisible();
    await page.getByRole("button", { name: "Cancel" }).click();

    // Register version 1.0.0 with validated DataContract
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

    // CSV Upload Run 1: Stable CSV
    await page.getByRole("link", { name: "New Monitoring Run" }).first().click();
    await page.getByRole("tab", { name: /Upload CSV Datasets/i }).click();
    await page.getByLabel(/Target Model/i).selectOption(customModelId);
    await page.getByLabel(/Reference Dataset/i).setInputFiles(REF_CSV);
    await page.getByLabel(/Current Dataset/i).setInputFiles(CUR_STABLE_CSV);
    await page.getByRole("button", { name: /Execute Monitoring Run/i }).click();
    await expect(page).toHaveURL(/\/runs\/.+/, { timeout: 30_000 });
    await expect(page.getByText("5,000 / 2,000")).toBeVisible();

    // CSV Upload Run 2: Non-default high_confidence_threshold = 0.85!
    await page.getByRole("link", { name: "New Monitoring Run" }).first().click();
    await page.getByRole("tab", { name: /Upload CSV Datasets/i }).click();
    await page.getByLabel(/Target Model/i).selectOption(customModelId);
    await page.getByLabel(/Reference Dataset/i).setInputFiles(REF_CSV);
    await page.getByLabel(/Current Dataset/i).setInputFiles(CUR_DEGRADED_CSV);
    await page
      .getByText("Advanced Monitoring Configuration JSON (optional)")
      .click();
    await page
      .locator("#cfg-monitoring")
      .fill('{"high_confidence_threshold": 0.85}');
    await page.getByRole("button", { name: /Execute Monitoring Run/i }).click();
    await expect(page).toHaveURL(/\/runs\/.+/, { timeout: 30_000 });
    const customHcRunId = (
      await page.getByTestId("report-run-id").textContent()
    )!.trim();

    // Verify backend actually computed with 0.85 and UI shows 85% (not hardcoded 90%)
    const customHcResp = await request.get(
      `${API_BASE}/api/v1/runs/${encodeURIComponent(customHcRunId)}`
    );
    expect(customHcResp.status()).toBe(200);
    const customHcJson = (await customHcResp.json()) as {
      report: {
        model_monitoring: {
          current_silent_failures: {
            confidence_threshold: number;
            high_confidence_labeled_records: number;
            high_confidence_incorrect_count: number;
          };
        };
      };
    };
    const sf85 = customHcJson.report.model_monitoring.current_silent_failures;
    expect(sf85.confidence_threshold).toBe(0.85);
    expect(sf85.high_confidence_labeled_records).toBeGreaterThan(147);

    await page.goto(`/runs/${encodeURIComponent(customHcRunId)}/failures`);
    await expect(
      page.getByRole("heading", { name: "Silent Failure Inspector" })
    ).toBeVisible();
    await expect(page.getByText("85%").first()).toBeVisible();
    await expect(
      page.getByText(
        `${sf85.high_confidence_incorrect_count} / ${sf85.high_confidence_labeled_records}`
      )
    ).toBeVisible();
    expect(await page.getByText(/confidence >= 90%/i).count()).toBe(0);

    // CSV Upload Run 3: Blocking Quality Failure (HTTP 422)
    await page.getByRole("link", { name: "New Monitoring Run" }).first().click();
    await page.getByRole("tab", { name: /Upload CSV Datasets/i }).click();
    await page.getByLabel(/Target Model/i).selectOption(customModelId);
    await page.getByLabel(/Reference Dataset/i).setInputFiles(REF_CSV);
    await page.getByLabel(/Current Dataset/i).setInputFiles(CUR_QUALITY_FAIL_CSV);
    await page.getByRole("button", { name: /Execute Monitoring Run/i }).click();
    await expect(page.getByTestId("run-execution-error")).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByTestId("run-execution-error")).toContainText(
      /HTTP 422|Blocking/i
    );

    // ------------------------------------------------------------------
    // 3. Seed Flagship & Analytical Scenarios via Demo Lab / API
    // ------------------------------------------------------------------
    await page.getByRole("tab", { name: /Synthetic Demo Lab/i }).click();
    await expect(
      page.getByTestId("scenario-card-monitoring_performance_degradation")
    ).toBeVisible();
    await expect(page.locator(".animate-pulse")).toHaveCount(0);
    await ensureTheme(page, "dark");
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "demo-lab.png"),
      fullPage: true,
    });

    await page
      .getByTestId("scenario-card-monitoring_performance_degradation")
      .click();
    await page.getByRole("button", { name: /Run Demo Scenario/i }).click();
    await expect(page).toHaveURL(/\/runs\/.+/, { timeout: 30_000 });
    const degradedRunId = (
      await page.getByTestId("report-run-id").textContent()
    )!.trim();

    const sliceRunId = await runDemoViaApi(request, "slice_hidden_failure");
    const numDriftRunId = await runDemoViaApi(request, "current_numerical_drift");
    const unlabeledRunId = await runDemoViaApi(request, "current_unlabeled");
    await runDemoViaApi(request, "monitoring_stable");
    await runDemoViaApi(request, "monitoring_miscalibration");

    // ------------------------------------------------------------------
    // 4. Journey B (Benchmark A) + Export Sanitized Report JSON + Privacy
    // ------------------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/performance`);
    await expect(page.getByText("51.35%").first()).toBeVisible();
    await expect(page.getByText("71.96%").first()).toBeVisible();
    await expect(page.getByText("-20.61 pp").first()).toBeVisible();
    await expect(page.getByText("0.4906").first()).toBeVisible();
    await expect(page.getByText("0.4163").first()).toBeVisible();
    await expect(page.getByText("0.2985").first()).toBeVisible();
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(200);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "model-performance.png"),
      fullPage: true,
    });

    // Verify Download Report JSON matches API exactly & strips record_id
    const apiReportRes = await request.get(
      `${API_BASE}/api/v1/runs/${encodeURIComponent(degradedRunId)}`
    );
    expect(apiReportRes.status()).toBe(200);
    const apiReportPayload = (await apiReportRes.json()) as {
      run_id: string;
      report: {
        model_monitoring: {
          current_silent_failures?: {
            top_failures?: Array<Record<string, unknown>>;
          };
        };
      };
    };

    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: /Download Report JSON/i }).click(),
    ]);
    const downloadPath = await download.path();
    expect(downloadPath).toBeTruthy();
    const exportedObj = JSON.parse(
      fs.readFileSync(downloadPath!, "utf-8")
    ) as typeof apiReportPayload;
    expect(exportedObj.run_id).toBe(degradedRunId);
    expect(exportedObj.report).toEqual(apiReportPayload.report);
    for (const rec of exportedObj.report.model_monitoring.current_silent_failures
      ?.top_failures ?? []) {
      expect(rec.record_id ?? null).toBeNull();
    }

    // Silent Failures Screenshot + Benchmarks
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/failures`);
    await expect(page.getByText("50 / 147").first()).toBeVisible();
    await expect(page.getByText("34.01%").first()).toBeVisible();
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(200);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "silent-failures.png"),
      fullPage: true,
    });

    // Calibration Lab Screenshot + Benchmarks
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/calibration`);
    await expect(page.getByText("0.2985").first()).toBeVisible();
    await expect(page.getByText("0.3501").first()).toBeVisible();
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(200);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "calibration-lab.png"),
      fullPage: true,
    });

    // Alert Center Screenshot + Authoritative Full Counts
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/alerts`);
    await expect(page.getByText("Total alerts: 43")).toBeVisible();
    await expect(page.getByTestId("severity-count-critical")).toContainText("1");
    await expect(page.getByTestId("severity-count-high")).toContainText("37");
    await expect(page.getByTestId("severity-count-warning")).toContainText("5");
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "alert-center.png"),
      fullPage: true,
    });

    // Drift Explorer Screenshot
    await page.goto(`/runs/${encodeURIComponent(numDriftRunId)}/drift`);
    await expect(page.getByText("income").first()).toBeVisible();
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(200);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "drift-explorer.png"),
      fullPage: true,
    });

    // ------------------------------------------------------------------
    // 5. Journey C (Benchmark B: slice_hidden_failure)
    // ------------------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(sliceRunId)}/slices`);
    await expect(
      page.locator('[data-status="action_required"]').first()
    ).toBeVisible();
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
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(200);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "slice-debugger.png"),
      fullPage: true,
    });

    // ------------------------------------------------------------------
    // 6. Journey D (Unlabeled) + Unknown Run 404 + History & Populated Overview
    // ------------------------------------------------------------------
    await page.goto(`/runs/${encodeURIComponent(unlabeledRunId)}/performance`);
    await expect(page.getByText("Unavailable").first()).toBeVisible();
    expect(await page.getByText("0.00%").count()).toBe(0);

    await page.goto("/runs/nonexistent_run_e2e");
    await expect(page.getByText("Monitoring Run Not Found")).toBeVisible();

    // History Screenshot
    await page.goto("/history");
    await expect(page.getByRole("heading", { name: "Run History" })).toBeVisible();
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(250);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "monitoring-history.png"),
      fullPage: true,
    });

    // Overview Dark & Light Screenshots
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Observability Workspace" })
    ).toBeVisible();
    await expect(page.getByText("Recent Monitoring Runs")).toBeVisible();
    await ensureTheme(page, "dark");
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-dark.png"),
      fullPage: true,
    });
    await ensureTheme(page, "light");
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "overview-light.png"),
      fullPage: true,
    });
    await ensureTheme(page, "dark");

    // ------------------------------------------------------------------
    // 7. Automated WCAG 2.2 AA Accessibility Audit (@axe-core/playwright)
    // ------------------------------------------------------------------
    const axeTargets = [
      { name: "overview-dark", url: "/", theme: "dark" as const },
      { name: "overview-light", url: "/", theme: "light" as const },
      { name: "models", url: "/models", theme: "dark" as const },
      { name: "runs-new", url: "/runs/new", theme: "dark" as const },
      {
        name: "run-report-dark",
        url: `/runs/${encodeURIComponent(degradedRunId)}`,
        theme: "dark" as const,
      },
      {
        name: "run-report-light",
        url: `/runs/${encodeURIComponent(degradedRunId)}`,
        theme: "light" as const,
      },
      {
        name: "performance",
        url: `/runs/${encodeURIComponent(degradedRunId)}/performance`,
        theme: "dark" as const,
      },
      {
        name: "slices",
        url: `/runs/${encodeURIComponent(sliceRunId)}/slices`,
        theme: "dark" as const,
      },
      {
        name: "calibration",
        url: `/runs/${encodeURIComponent(degradedRunId)}/calibration`,
        theme: "dark" as const,
      },
      {
        name: "alerts",
        url: `/runs/${encodeURIComponent(degradedRunId)}/alerts`,
        theme: "dark" as const,
      },
      { name: "history", url: "/history", theme: "dark" as const },
    ];

    const axeSummary: Array<{
      target: string;
      critical: number;
      serious: number;
      moderate: number;
      minor: number;
      violationIds: string[];
    }> = [];

    for (const target of axeTargets) {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.goto(target.url);
      await ensureTheme(page, target.theme);
      await page.waitForTimeout(250);

      const results = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
        .analyze();

      const critical = results.violations.filter((v) => v.impact === "critical");
      const serious = results.violations.filter((v) => v.impact === "serious");
      const moderate = results.violations.filter((v) => v.impact === "moderate");
      const minor = results.violations.filter((v) => v.impact === "minor");

      axeSummary.push({
        target: target.name,
        critical: critical.length,
        serious: serious.length,
        moderate: moderate.length,
        minor: minor.length,
        violationIds: results.violations.map((v) => `${v.id}(${v.impact})`),
      });

      expect(
        [...critical, ...serious].map((v) => ({
          target: target.name,
          id: v.id,
          impact: v.impact,
          help: v.help,
          nodes: v.nodes.slice(0, 2).map((n) => n.html),
        }))
      ).toEqual([]);
    }

    // ------------------------------------------------------------------
    // 8. Complete 88-Check Responsive Matrix (11 routes x 4 viewports x 2 themes)
    // ------------------------------------------------------------------
    const matrixRoutes = [
      { key: "01_overview", url: "/" },
      { key: "02_models", url: "/models" },
      { key: "03_runs_new", url: "/runs/new" },
      { key: "04_run_overview", url: `/runs/${encodeURIComponent(degradedRunId)}` },
      { key: "05_drift", url: `/runs/${encodeURIComponent(numDriftRunId)}/drift` },
      {
        key: "06_performance",
        url: `/runs/${encodeURIComponent(degradedRunId)}/performance`,
      },
      {
        key: "07_failures",
        url: `/runs/${encodeURIComponent(degradedRunId)}/failures`,
      },
      { key: "08_slices", url: `/runs/${encodeURIComponent(sliceRunId)}/slices` },
      {
        key: "09_calibration",
        url: `/runs/${encodeURIComponent(degradedRunId)}/calibration`,
      },
      {
        key: "10_alerts",
        url: `/runs/${encodeURIComponent(degradedRunId)}/alerts`,
      },
      { key: "11_history", url: "/history" },
    ];

    const viewports = [
      { label: "1440x900", width: 1440, height: 900 },
      { label: "1024x768", width: 1024, height: 768 },
      { label: "768x1024", width: 768, height: 1024 },
      { label: "390x844", width: 390, height: 844 },
    ];

    const themes = ["dark", "light"] as const;
    let matrixCompleted = 0;

    for (const route of matrixRoutes) {
      await page.goto(route.url);
      await expect(page.locator("h1").first()).toBeVisible({ timeout: 10_000 });

      for (const theme of themes) {
        await ensureTheme(page, theme);

        for (const vp of viewports) {
          await page.setViewportSize({ width: vp.width, height: vp.height });
          await page.waitForTimeout(160);

          const layoutCheck = await page.evaluate(() => {
            const overflow =
              document.documentElement.scrollWidth > window.innerWidth;
            const h1 = document.querySelector("h1");
            const h1Rect = h1 ? h1.getBoundingClientRect() : null;
            const charts = Array.from(
              document.querySelectorAll(".js-plotly-plot")
            ).map((el) => {
              const r = el.getBoundingClientRect();
              return { right: r.right, width: r.width };
            });
            return {
              scrollWidth: document.documentElement.scrollWidth,
              innerWidth: window.innerWidth,
              overflow,
              h1Ok:
                h1Rect !== null &&
                h1Rect.width > 0 &&
                h1Rect.right <= window.innerWidth + 2,
              chartOverflow: charts.some((c) => c.right > window.innerWidth + 4),
            };
          });

          expect(
            layoutCheck.overflow,
            `${route.key} ${vp.label} ${theme}: scrollWidth=${layoutCheck.scrollWidth} > innerWidth=${layoutCheck.innerWidth}`
          ).toBe(false);
          expect(
            layoutCheck.h1Ok,
            `${route.key} ${vp.label} ${theme}: h1 clipped or invisible`
          ).toBe(true);
          expect(
            layoutCheck.chartOverflow,
            `${route.key} ${vp.label} ${theme}: chart overflowed viewport`
          ).toBe(false);

          await page.screenshot({
            path: path.join(
              MATRIX_DIR,
              `${route.key}_${vp.label}_${theme}.png`
            ),
            fullPage: false,
          });

          matrixCompleted += 1;
        }
      }
    }

    expect(matrixCompleted).toBe(88);

    // ------------------------------------------------------------------
    // 9. Mobile Navigation Drawer + Mobile Documentation Screenshot (390x844)
    // ------------------------------------------------------------------
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/runs/${encodeURIComponent(degradedRunId)}/performance`);
    await ensureTheme(page, "dark");
    await expect(page.locator("h1").first()).toBeVisible();
    await expect(
      page.locator(".js-plotly-plot .main-svg").first()
    ).toBeVisible({ timeout: 10_000 });
    await page.waitForTimeout(200);
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "mobile-workspace.png"),
      fullPage: true,
    });

    await page.getByTestId("mobile-menu-button").click();
    const drawer = page.getByRole("dialog", { name: "Mobile navigation" });
    await expect(drawer).toBeVisible();
    const axeMobile = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    expect(
      axeMobile.violations.filter(
        (v) => v.impact === "critical" || v.impact === "serious"
      )
    ).toEqual([]);
    await page.keyboard.press("Escape");
    await expect(drawer).not.toBeVisible();

    // Persist audit report summary in ignored test-results for verification inspection
    fs.writeFileSync(
      path.join(MATRIX_DIR, "phase_e_audit_summary.json"),
      JSON.stringify(
        {
          matrixCompleted,
          expectedMatrixChecks: 88,
          axeSummary,
          plotlyLoadedOnLanding: plotlyOnLanding.length,
          initialApiRequests: initialApiCalls.length,
        },
        null,
        2
      )
    );

    const unexpectedErrors = consoleErrors.filter(
      (msg) =>
        !msg.includes("Failed to load resource") && !msg.includes("status of 422") && !msg.includes("status of 409") && !msg.includes("status of 404")
    );
    expect(unexpectedErrors).toEqual([]);
  });
});
