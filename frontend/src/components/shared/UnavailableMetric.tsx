import React from "react";
import { MinusCircle } from "lucide-react";
import { cn } from "@/lib/utils/cn";

export function UnavailableMetric({
  label = "Unavailable",
  reason,
  className,
}: {
  label?: string;
  reason?: string;
  className?: string;
}) {
  return (
    <span
      title={reason}
      className={cn(
        "inline-flex items-center gap-1.5 text-xs font-mono-tech text-[var(--status-unavailable)]",
        className
      )}
    >
      <MinusCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
