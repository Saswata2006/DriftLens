import React from "react";
import { cn } from "@/lib/utils/cn";

export function LoadingSkeleton({
  rows = 3,
  className,
}: {
  rows?: number;
  className?: string;
}) {
  return (
    <div
      aria-busy="true"
      aria-label="Loading content"
      className={cn("space-y-3", className)}
    >
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="h-10 w-full animate-pulse rounded-md bg-[var(--bg-elevated)] border border-[var(--border-subtle)]"
        />
      ))}
    </div>
  );
}
