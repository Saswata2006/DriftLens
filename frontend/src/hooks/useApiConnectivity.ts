"use client";

import { useQuery } from "@tanstack/react-query";
import { driftLensApi } from "@/lib/api/client";
import { queryKeys } from "@/lib/query/keys";

export type ConnectivityState = "checking" | "connected" | "degraded" | "disconnected";

export interface ApiConnectivityInfo {
  state: ConnectivityState;
  databaseStatus: string | null;
  activeRuns: number | null;
  maxConcurrentRuns: number | null;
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

  if (healthQuery.isLoading) {
    return {
      state: "checking",
      databaseStatus: null,
      activeRuns: null,
      maxConcurrentRuns: null,
      errorMessage: null,
    };
  }

  if (healthQuery.isError) {
    return {
      state: "disconnected",
      databaseStatus: null,
      activeRuns: null,
      maxConcurrentRuns: null,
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
      errorMessage:
        readinessQuery.error instanceof Error
          ? readinessQuery.error.message
          : "Database readiness check failed.",
    };
  }

  if (readinessQuery.data) {
    return {
      state: "connected",
      databaseStatus: readinessQuery.data.database,
      activeRuns: readinessQuery.data.active_runs,
      maxConcurrentRuns: readinessQuery.data.max_concurrent_runs,
      errorMessage: null,
    };
  }

  return {
    state: "checking",
    databaseStatus: null,
    activeRuns: null,
    maxConcurrentRuns: null,
    errorMessage: null,
  };
}
