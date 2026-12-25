import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import OverviewPage from "@/app/page";
import { AppShell } from "@/components/layout/AppShell";
import { resolveNavHref } from "@/components/layout/navigation";
import { QueryProvider } from "@/providers/QueryProvider";
import { ThemeProvider } from "@/providers/ThemeProvider";
import { WorkspaceProvider } from "@/providers/WorkspaceProvider";

function renderWithProviders(ui: React.ReactNode) {
  return render(
    <ThemeProvider>
      <QueryProvider>
        <WorkspaceProvider>
          <AppShell>{ui}</AppShell>
        </WorkspaceProvider>
      </QueryProvider>
    </ThemeProvider>
  );
}

describe("Application shell, theme switching, and empty overview", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("disables analysis navigation when no run is selected", () => {
    expect(
      resolveNavHref(
        { label: "Data Drift", href: "/drift", segment: "drift", icon: (() => null) as never, requiresRun: true },
        null
      )
    ).toBeNull();
    expect(
      resolveNavHref(
        { label: "Data Drift", href: "/drift", segment: "drift", icon: (() => null) as never, requiresRun: true },
        "run_123"
      )
    ).toBe("/runs/run_123/drift");
  });

  it("renders connected empty workspace, theme toggle, and disabled analysis links", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.endsWith("/health")) {
          return new Response(JSON.stringify({ status: "ok", service: "driftlens-api" }), { status: 200 });
        }
        if (url.endsWith("/ready")) {
          return new Response(JSON.stringify({ status: "ready" }), { status: 200 });
        }
        if (url.endsWith("/api/v1/ops/metrics")) {
          return new Response(JSON.stringify({ active_monitoring_runs: 0, max_concurrent_runs: 1, database_ready: true }), { status: 200 });
        }
        if (url.includes("/api/v1/models")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }), { status: 200 });
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }), { status: 200 });
        }
        return new Response("not found", { status: 404 });
      })
    );

    renderWithProviders(<OverviewPage />);

    await waitFor(() => {
      expect(screen.getByText("No monitoring runs recorded yet")).toBeInTheDocument();
    });
    expect(screen.getAllByTestId("api-connection-indicator")[0]).toHaveAttribute(
      "data-connectivity",
      "connected"
    );
    await waitFor(() => expect(screen.getByText("0 / 1")).toBeInTheDocument());

    // Analysis links should be disabled when no run exists
    const driftItem = screen.getByText("Data Drift").parentElement;
    expect(driftItem).toHaveAttribute("aria-disabled", "true");

    // Theme switching toggles .dark on <html>
    const toggle = screen.getByTestId("theme-toggle");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    fireEvent.click(toggle);
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    fireEvent.click(toggle);
    expect(document.documentElement.classList.contains("dark")).toBe(true);
  });
});
