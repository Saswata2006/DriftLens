import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  ModelRegistryView,
  validateContractDraft,
} from "@/features/models/ModelRegistryView";
import type { DataContract } from "@/lib/schemas/api";
import { QueryProvider } from "@/providers/QueryProvider";
import { WorkspaceProvider } from "@/providers/WorkspaceProvider";

function renderModelRegistry() {
  return render(
    <QueryProvider>
      <WorkspaceProvider>
        <ModelRegistryView />
      </WorkspaceProvider>
    </QueryProvider>
  );
}

const VALID_CONTRACT: DataContract = {
  task_type: "binary_classification",
  monitoring_mode: "full",
  numerical_features: ["age", "income"],
  categorical_features: ["loan_purpose"],
  record_id_column: "record_id",
  probability_column: "probability",
  prediction_column: "prediction",
  ground_truth_column: "actual",
  timestamp_column: "timestamp",
  positive_label: 1,
  negative_label: 0,
};

describe("Model Registry & DataContract validation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("validates DataContract rules accurately", () => {
    expect(validateContractDraft(VALID_CONTRACT)).toBeNull();

    expect(
      validateContractDraft({
        ...VALID_CONTRACT,
        numerical_features: [],
        categorical_features: [],
      })
    ).toMatch(/at least one/i);

    expect(
      validateContractDraft({
        ...VALID_CONTRACT,
        numerical_features: ["age", "probability"],
      })
    ).toMatch(/excluded from feature lists/i);

    expect(
      validateContractDraft({
        ...VALID_CONTRACT,
        positive_label: 1,
        negative_label: 1,
      })
    ).toMatch(/distinct/i);

    expect(
      validateContractDraft({
        ...VALID_CONTRACT,
        monitoring_mode: "full",
        ground_truth_column: null,
      })
    ).toMatch(/requires/i);
  });

  it("validates empty model registration fields and surfaces HTTP 409 conflict", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.includes("/api/v1/models") && (!init?.method || init.method === "GET")) {
          if (url.includes("/api/v1/models/")) {
            return new Response(
              JSON.stringify({
                model_id: "existing_m",
                name: "Existing Model",
                description: null,
                task_type: "binary_classification",
                created_at: "2026-01-01T00:00:00Z",
                metadata: {},
                versions: [],
              }),
              { status: 200 }
            );
          }
          return new Response(
            JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }),
            { status: 200 }
          );
        }
        if (url.endsWith("/api/v1/models") && init?.method === "POST") {
          return new Response(
            JSON.stringify({
              error: {
                code: "conflict",
                message: "Model 'loan_v1' already exists.",
              },
            }),
            { status: 409 }
          );
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(
            JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }),
            { status: 200 }
          );
        }
        return new Response("not found", { status: 404 });
      })
    );

    renderModelRegistry();

    await waitFor(() => {
      expect(screen.getByText("No models registered")).toBeInTheDocument();
    });

    // Open registration form
    fireEvent.click(screen.getByTestId("toggle-register-model"));

    // Empty name validation
    const submitBtn = screen.getByTestId("submit-register-model");
    fireEvent.click(submitBtn);
    expect(screen.getByText("Model name is required.")).toBeInTheDocument();

    // Conflict (HTTP 409) surfaced cleanly
    fireEvent.change(screen.getByLabelText(/Model Name/i), {
      target: { value: "Loan Model" },
    });
    fireEvent.change(screen.getByLabelText(/Model ID/i), {
      target: { value: "loan_v1" },
    });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByText(/Model 'loan_v1' already exists/i)).toBeInTheDocument();
    });
  });

  it("prevents duplicate submissions while model registration is in flight and validates version form", async () => {
    let resolvePost: (val: Response) => void = () => {};
    let postCallCount = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/auth/session")) {
          return new Response(JSON.stringify({ csrf_token: "unit-test-csrf" }), { status: 200 });
        }
        if (url.endsWith("/api/v1/models") && init?.method === "POST") {
          postCallCount += 1;
          return new Promise<Response>((resolve) => {
            resolvePost = resolve;
          });
        }
        if (url.includes("/api/v1/models/loan_model") && (!init?.method || init.method === "GET")) {
          return new Response(
            JSON.stringify({
              model_id: "loan_model",
              name: "Loan Model",
              description: "Test",
              task_type: "binary_classification",
              created_at: "2026-01-01T00:00:00Z",
              metadata: {},
              versions: [],
            }),
            { status: 200 }
          );
        }
        if (url.includes("/api/v1/models")) {
          return new Response(
            JSON.stringify({
              items: [
                {
                  model_id: "loan_model",
                  name: "Loan Model",
                  description: "Test",
                  task_type: "binary_classification",
                  created_at: "2026-01-01T00:00:00Z",
                  metadata: {},
                },
              ],
              total: 1,
              limit: 100,
              offset: 0,
            }),
            { status: 200 }
          );
        }
        if (url.includes("/api/v1/runs")) {
          return new Response(
            JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }),
            { status: 200 }
          );
        }
        return new Response("not found", { status: 404 });
      })
    );

    renderModelRegistry();

    await waitFor(() => {
      expect(screen.getByTestId("toggle-register-version")).toBeInTheDocument();
    });

    // Open version registration form and test client validation
    fireEvent.click(screen.getByTestId("toggle-register-version"));
    fireEvent.change(screen.getByLabelText(/Numerical Features/i), {
      target: { value: "" },
    });
    fireEvent.change(screen.getByLabelText(/Categorical Features/i), {
      target: { value: "" },
    });
    fireEvent.click(screen.getByTestId("submit-register-version"));
    expect(
      screen.getByText(/Declare at least one numerical or categorical feature/i)
    ).toBeInTheDocument();

    // Prevent duplicate model submission while request is pending
    fireEvent.click(screen.getByTestId("toggle-register-model"));
    fireEvent.change(screen.getByLabelText(/Model Name/i), {
      target: { value: "Concurrent Model" },
    });
    const regBtn = screen.getByTestId("submit-register-model");
    fireEvent.click(regBtn);
    fireEvent.click(regBtn);

    await waitFor(() => {
      expect(postCallCount).toBe(1);
    });
    expect(regBtn).toBeDisabled();

    resolvePost(
      new Response(
        JSON.stringify({
          model_id: "concurrent_model",
          name: "Concurrent Model",
          description: null,
          task_type: "binary_classification",
          created_at: "2026-01-01T00:00:00Z",
          metadata: {},
        }),
        { status: 201 }
      )
    );
  });
});
