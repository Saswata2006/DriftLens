import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useApiConnectivity } from "@/hooks/useApiConnectivity";
import { DriftLensApiError, driftLensApi } from "@/lib/api/client";

function wrapper({ children }: { children: React.ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

afterEach(() => vi.restoreAllMocks());

describe("authenticated backend capacity", () => {
  it("loads capacity only after readiness and preserves a real zero", async () => {
    let finishMetrics!: (value: { active_monitoring_runs: number; max_concurrent_runs: number; database_ready: boolean }) => void;
    const pendingMetrics = new Promise<{ active_monitoring_runs: number; max_concurrent_runs: number; database_ready: boolean }>(resolve => { finishMetrics = resolve; });
    vi.spyOn(driftLensApi, "getHealth").mockResolvedValue({ status: "ok" });
    vi.spyOn(driftLensApi, "getReadiness").mockResolvedValue({ status: "ready" });
    const metrics = vi.spyOn(driftLensApi, "getOperationalMetrics").mockReturnValue(pendingMetrics);
    const { result } = renderHook(useApiConnectivity, { wrapper });

    expect(result.current.capacityState).toBe("loading");
    expect(result.current.activeRuns).toBeNull();
    await waitFor(() => expect(metrics).toHaveBeenCalledOnce());
    expect(result.current.capacityState).toBe("loading");
    finishMetrics({ active_monitoring_runs: 0, max_concurrent_runs: 1, database_ready: true });
    await waitFor(() => expect(result.current.capacityState).toBe("available"));
    expect(result.current.state).toBe("connected");
    expect([result.current.activeRuns, result.current.maxConcurrentRuns]).toEqual([0, 1]);
  });

  it("does not query private metrics while the backend is disconnected", async () => {
    vi.spyOn(driftLensApi, "getHealth").mockRejectedValue(new DriftLensApiError(0, "network_error", "offline"));
    const metrics = vi.spyOn(driftLensApi, "getOperationalMetrics");
    const { result } = renderHook(useApiConnectivity, { wrapper });
    await waitFor(() => expect(result.current.state).toBe("disconnected"));
    expect(result.current.capacityState).toBe("unavailable");
    expect(result.current.activeRuns).toBeNull();
    expect(metrics).not.toHaveBeenCalled();
  });

  it.each([
    [new DriftLensApiError(401, "unauthorized", "Authentication required"), "authentication_required"],
    [new DriftLensApiError(503, "service_unavailable", "Metrics unavailable"), "unavailable"],
  ] as const)("hides capacity when protected metrics fail", async (error, expected) => {
    vi.spyOn(driftLensApi, "getHealth").mockResolvedValue({ status: "ok" });
    vi.spyOn(driftLensApi, "getReadiness").mockResolvedValue({ status: "ready" });
    vi.spyOn(driftLensApi, "getOperationalMetrics").mockRejectedValue(error);
    const { result } = renderHook(useApiConnectivity, { wrapper });
    await waitFor(() => expect(result.current.capacityState).toBe(expected));
    expect(result.current.activeRuns).toBeNull();
    expect(result.current.maxConcurrentRuns).toBeNull();
  });

  it("hides counts when operational metrics report database unready", async () => {
    vi.spyOn(driftLensApi, "getHealth").mockResolvedValue({ status: "ok" });
    vi.spyOn(driftLensApi, "getReadiness").mockResolvedValue({ status: "ready" });
    vi.spyOn(driftLensApi, "getOperationalMetrics").mockResolvedValue({ active_monitoring_runs: 0, max_concurrent_runs: 1, database_ready: false });
    const { result } = renderHook(useApiConnectivity, { wrapper });
    await waitFor(() => expect(result.current.capacityState).toBe("unavailable"));
    expect(result.current.activeRuns).toBeNull();
  });
});
