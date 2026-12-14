import React from "react";
import { cn } from "@/lib/utils/cn";

export interface DataTableColumn<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  render: (row: T) => React.ReactNode;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  emptyMessage = "No records available.",
  className,
}: {
  columns: DataTableColumn<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  emptyMessage?: string;
  className?: string;
}) {
  if (rows.length === 0) {
    return (
      <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] px-4 py-6 text-center text-xs text-[var(--text-secondary)]">
        {emptyMessage}
      </div>
    );
  }

  return (
    <div
      tabIndex={0}
      role="region"
      aria-label="Scrollable data table"
      className={cn("w-full overflow-x-auto rounded-md border border-[var(--border-subtle)]", className)}
    >
      <table className="w-full border-collapse text-left text-xs">
        <thead className="bg-[var(--bg-elevated)] text-[var(--text-secondary)] border-b border-[var(--border-subtle)]">
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                scope="col"
                className={cn(
                  "px-3 py-2 font-medium uppercase tracking-wider whitespace-nowrap",
                  col.align === "right" ? "text-right" : "text-left"
                )}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--border-subtle)] bg-[var(--bg-card)]">
          {rows.map((row) => (
            <tr key={rowKey(row)} className="hover:bg-[var(--bg-elevated)]/50 transition-colors">
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={cn(
                    "px-3 py-2.5 text-[var(--text-primary)] whitespace-nowrap",
                    col.align === "right" ? "text-right font-mono-tech" : "text-left"
                  )}
                >
                  {col.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
