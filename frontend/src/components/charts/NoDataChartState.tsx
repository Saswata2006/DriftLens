import React from "react";
import { Ban } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export function NoDataChartState({
  title = "Chart unavailable",
  reason,
  className,
}: {
  title?: string;
  reason: string;
  className?: string;
}) {
  return (
    <div
      role="status"
      className={cn(
        "rounded-md border border-dashed border-[var(--border-subtle)] bg-[var(--bg-app)] p-6 text-center flex flex-col items-center justify-center gap-2 min-h-[200px]",
        className
      )}
    >
      <Ban
        className="h-5 w-5 text-[var(--status-unavailable)]"
        aria-hidden="true"
      />
      <p className="text-xs font-semibold text-[var(--text-primary)]">{title}</p>
      <p className="text-xs text-[var(--text-secondary)] max-w-md leading-relaxed">
        {reason}
      </p>
    </div>
  );
}
