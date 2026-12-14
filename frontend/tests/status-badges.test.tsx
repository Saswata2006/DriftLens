import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { SeverityBadge } from "@/components/shared/SeverityBadge";
import { UnavailableMetric } from "@/components/shared/UnavailableMetric";
import type { AlertSeverity, OverallMonitoringStatus } from "@/lib/schemas/api";

describe("StatusBadge and SeverityBadge", () => {
  it("renders all seven backend monitoring statuses", () => {
    const statuses: OverallMonitoringStatus[] = [
      "healthy",
      "warning",
      "action_required",
      "critical",
      "limited_visibility",
      "insufficient_data",
      "invalid_input",
    ];
    for (const s of statuses) {
      const { unmount } = render(<StatusBadge status={s} />);
      expect(screen.getByText(/Healthy|Warning|Action Required|Critical|Limited Visibility|Insufficient Data|Invalid Input/)).toBeInTheDocument();
      unmount();
    }
  });

  it("renders all alert severity badges and unavailable metric", () => {
    const severities: AlertSeverity[] = ["info", "warning", "high", "critical"];
    for (const sev of severities) {
      const { unmount } = render(<SeverityBadge severity={sev} />);
      expect(screen.getByText(/Info|Warning|High|Critical/)).toBeInTheDocument();
      unmount();
    }
    render(<UnavailableMetric reason="Ground truth missing" />);
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
  });
});
