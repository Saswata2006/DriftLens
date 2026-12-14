"use client";

import React, { useState } from "react";
import { Download, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/Button";
import {
  buildReportExportFilename,
  serializeSanitizedRunReport,
  triggerJsonDownload,
} from "@/lib/analytics/history";
import { driftLensApi } from "@/lib/api/client";
import type { MonitoringRunDetail } from "@/lib/schemas/api";

export function ReportDownloadButton({
  runId,
  runDetail,
  variant = "secondary",
  size = "sm",
  label = "Download Report JSON",
}: {
  runId: string;
  runDetail?: MonitoringRunDetail;
  variant?: "primary" | "secondary" | "ghost";
  size?: "sm" | "md";
  label?: string;
}) {
  const [isDownloading, setIsDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleDownload = async () => {
    if (isDownloading) return;
    setError(null);
    setIsDownloading(true);
    try {
      const detail = runDetail ?? (await driftLensApi.getRun(runId));
      const filename = buildReportExportFilename(detail);
      const jsonStr = serializeSanitizedRunReport(detail);
      triggerJsonDownload(filename, jsonStr);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to export report JSON."
      );
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <div className="inline-flex flex-col items-end gap-1">
      <Button
        type="button"
        variant={variant}
        size={size}
        disabled={isDownloading}
        onClick={() => void handleDownload()}
        title="Exports persisted sanitized JSON (record_id removed; aggregate and slice counts may remain sensitive)"
      >
        {isDownloading ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        ) : (
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
        )}
        <span>{label}</span>
      </Button>
      {error ? (
        <span role="alert" className="text-[11px] text-[var(--status-critical)]">
          {error}
        </span>
      ) : null}
    </div>
  );
}
