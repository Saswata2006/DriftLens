import React from "react";
import { cn } from "@/lib/utils/cn";

export interface LegendItem {
  label: string;
  color: string;
  dashed?: boolean;
}

export function ChartLegend({
  items,
  className,
}: {
  items: LegendItem[];
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-center gap-4 text-xs text-[var(--text-secondary)]",
        className
      )}
    >
      {items.map((item) => (
        <div key={item.label} className="inline-flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className={cn(
              "inline-block h-2.5 w-4 rounded-xs",
              item.dashed && "border-t-2 border-dashed h-0"
            )}
            style={
              item.dashed
                ? { borderColor: item.color }
                : { backgroundColor: item.color }
            }
          />
          <span>{item.label}</span>
        </div>
      ))}
    </div>
  );
}
