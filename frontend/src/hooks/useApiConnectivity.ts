"use client";

import { useQuery } from "@tanstack/react-query";
import { DriftLensApiError, driftLensApi } from "@/lib/api/client";
import { queryKeys } from "@/lib/query/keys";

export type ConnectivityState = "checking" | "connected" | "degraded" | "disconnected";
export type CapacityState = "loading" | "available" | "unavailable" | "authentication_required";

export interface ApiConnectivityInfo {
  state: ConnectivityState;
  databaseStatus: string | null;
  activeRuns: number | null;
  maxConcurrentRuns: number | null;
  capacityState: CapacityState;
  errorMessage: string | null;
}

export function useApiConnectivity(): ApiConnectivityInfo {
  const healthQuery = useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => driftLensApi.getHealth(signal),
    refetchInterval: 30_000,
    retry: 0,
  });

  const readinessQuery = useQuery({
    queryKey: queryKeys.readiness,
    queryFn: ({ signal }) => driftLensApi.getReadiness(signal),
    enabled: healthQuery.isSuccess,
    refetchInterval: 30_000,
    retry: 0,
  });

  const metricsQuery = useQuery({
    queryKey: queryKeys.operationalMetrics,
    queryFn: ({ signal }) => driftLensApi.getOperationalMetrics(signal),
    enabled: readinessQuery.isSuccess,
    refetchInterval: 30_000,
    retry: 0,
  });

  if (healthQuery.isLoading) {
    return {
      state: "checking",
      databaseStatus: null,
      activeRuns: null,
      maxConcurrentRuns: null,
      capacityState: "loading",
      errorMessage: null,
    };
  }

  if (healthQuery.isError) {
    return {
      state: "disconnected",
      databaseStatus: null,
      activeRuns: null,
      maxConcurrentRuns: null,
      capacityState: "unavailable",
      errorMessage:
        healthQuery.error instanceof Error
          ? healthQuery.error.message
          : "Backend API is unreachable.",
    };
  }

  if (readinessQuery.isError) {
    return {
      state: "degraded",
      databaseStatus: "unavailable",
      activeRuns: null,
      maxConcurrentRuns: null,
      capacityState: "unavailable",
      errorMessage:
        readinessQuery.error instanceof Error
          ? readinessQuery.error.message
          : "Database readiness check failed.",
    };
  }

  if (readinessQuery.data) {
    const metrics = metricsQuery.data;
    const capacityState: CapacityState = metricsQuery.isError
      ? metricsQuery.error instanceof DriftLensApiError && metricsQuery.error.status === 401
        ? "authentication_required"
        : "unavailable"
      : metrics && metrics.database_ready
        ? "available"
        : metrics && !metrics.database_ready
          ? "unavailable"
          : "loading";
    return {
      state: "connected",
      databaseStatus: "ready",
      activeRuns: capacityState === "available" ? metrics!.active_monitoring_runs : null,
      maxConcurrentRuns: capacityState === "available" ? metrics!.max_concurrent_runs : null,
      capacityState,
      errorMessage: null,
    };
  }

  return {
    state: "checking",
    databaseStatus: null,
    activeRuns: null,
    maxConcurrentRuns: null,
    capacityState: "loading",
    errorMessage: null,
  };
}
