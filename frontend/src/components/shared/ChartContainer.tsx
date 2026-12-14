import React from "react";
import { LoadingSkeleton } from "@/components/shared/LoadingSkeleton";
import { EmptyState } from "@/components/shared/EmptyState";
import { cn } from "@/lib/utils/cn";

export function ChartContainer({
  title,
  subtitle,
  isLoading = false,
  isEmpty = false,
  emptyMessage = "No chart data available for the current selection.",
  children,
  className,
}: {
  title: string;
  subtitle?: string;
  isLoading?: boolean;
  isEmpty?: boolean;
  emptyMessage?: string;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 flex flex-col gap-3",
        className
      )}
    >
      <div>
        <h3 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
        {subtitle ? (
          <p className="text-xs text-[var(--text-secondary)] mt-0.5">{subtitle}</p>
        ) : null}
      </div>
      {isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : isEmpty ? (
        <EmptyState title="No visualization data" description={emptyMessage} />
      ) : (
        <div className="min-h-[220px] w-full min-w-0 overflow-hidden">{children}</div>
      )}
    </div>
  );
}
