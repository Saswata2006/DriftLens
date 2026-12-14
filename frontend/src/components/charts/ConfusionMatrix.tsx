"use client";

import React, { useState } from "react";
import { NoDataChartState } from "@/components/charts/NoDataChartState";
import { SectionCard } from "@/components/shared/SectionCard";
import { buildConfusionMatrixCells } from "@/lib/analytics/helpers";
import { formatInteger } from "@/lib/formatters/metrics";
import type { ConfusionMatrixResult } from "@/lib/schemas/api";
import { cn } from "@/lib/utils/cn";

export function ConfusionMatrix({
  referenceMatrix,
  currentMatrix,
  title = "Binary Confusion Matrix",
  defaultBatch = "current",
  testId = "confusion-matrix",
}: {
  referenceMatrix?: ConfusionMatrixResult | null;
  currentMatrix?: ConfusionMatrixResult | null;
  title?: string;
  defaultBatch?: "reference" | "current";
  testId?: string;
}) {
  const [selectedBatch, setSelectedBatch] = useState<"reference" | "current">(
    defaultBatch
  );
  const [viewMode, setViewMode] = useState<"counts" | "normalized">("counts");

  const activeBatch =
    selectedBatch === "current"
      ? currentMatrix ?? null
      : referenceMatrix ?? null;

  const hasRef = Boolean(referenceMatrix);
  const hasCur = Boolean(currentMatrix);

  return (
    <div data-testid={testId}>
      <SectionCard
        title={title}
      description="Rows show actual labels; columns show supplied predicted labels (matrix layout [[TN, FP], [FN, TP]])."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          {hasRef || hasCur ? (
            <div
              role="group"
              aria-label="Confusion matrix dataset selector"
              className="inline-flex rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-0.5 text-[11px]"
            >
              <button
                type="button"
                disabled={!hasCur}
                onClick={() => setSelectedBatch("current")}
                className={cn(
                  "rounded px-2 py-1 font-medium transition-colors disabled:opacity-40 cursor-pointer",
                  selectedBatch === "current"
                    ? "bg-[var(--accent-primary-muted)] text-[var(--accent-primary)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                )}
              >
                Current
              </button>
              <button
                type="button"
                disabled={!hasRef}
                onClick={() => setSelectedBatch("reference")}
                className={cn(
                  "rounded px-2 py-1 font-medium transition-colors disabled:opacity-40 cursor-pointer",
                  selectedBatch === "reference"
                    ? "bg-[var(--accent-primary-muted)] text-[var(--accent-primary)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                )}
              >
                Reference
              </button>
            </div>
          ) : null}

          <div
            role="group"
            aria-label="Confusion matrix value format"
            className="inline-flex rounded border border-[var(--border-subtle)] bg-[var(--bg-app)] p-0.5 text-[11px]"
          >
            <button
              type="button"
              onClick={() => setViewMode("counts")}
              className={cn(
                "rounded px-2 py-1 font-medium transition-colors cursor-pointer",
                viewMode === "counts"
                  ? "bg-[var(--accent-primary-muted)] text-[var(--accent-primary)]"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              )}
            >
              Counts
            </button>
            <button
              type="button"
              onClick={() => setViewMode("normalized")}
              className={cn(
                "rounded px-2 py-1 font-medium transition-colors cursor-pointer",
                viewMode === "normalized"
                  ? "bg-[var(--accent-primary-muted)] text-[var(--accent-primary)]"
                  : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              )}
            >
              Row-Normalized %
            </button>
          </div>
        </div>
      }
    >
      {!activeBatch ? (
        <NoDataChartState
          title="Confusion matrix unavailable"
          reason={`Ground-truth or prediction labels are missing or insufficient for the ${selectedBatch} batch.`}
        />
      ) : (
        (() => {
          const grid = buildConfusionMatrixCells(activeBatch, viewMode);
          const negLabel = String(activeBatch.labels[0] ?? "0");
          const posLabel = String(activeBatch.labels[1] ?? "1");

          return (
            <div className="space-y-3">
              <div
                tabIndex={0}
                role="region"
                aria-label={`${title} table`}
                className="overflow-x-auto rounded-md"
              >
                <table className="w-full border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                      <th scope="col" className="p-2 text-left font-medium">
                        Actual \ Predicted
                      </th>
                      <th scope="col" className="p-2 text-center font-mono-tech font-medium">
                        Pred {negLabel} (Neg)
                      </th>
                      <th scope="col" className="p-2 text-center font-mono-tech font-medium">
                        Pred {posLabel} (Pos)
                      </th>
                      <th scope="col" className="p-2 text-right font-medium">
                        Row Total
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {grid.map((row, rowIdx) => {
                      const rowTotal = row[0].count + row[1].count;
                      return (
                        <tr key={rowIdx}>
                          <th
                            scope="row"
                            className="p-2.5 text-left font-mono-tech font-medium text-[var(--text-secondary)] whitespace-nowrap"
                          >
                            {row[0].rowLabel} ({rowIdx === 0 ? "Neg" : "Pos"})
                          </th>
                          {row.map((cell) => {
                            const isDiagonal =
                              cell.role === "TN" || cell.role === "TP";
                            const intensity =
                              cell.normalized !== null
                                ? Math.max(0.06, Math.min(0.18, cell.normalized * 0.18))
                                : 0.05;

                            return (
                              <td
                                key={cell.role}
                                data-cell-role={cell.role}
                                className="p-1.5"
                              >
                                <div
                                  style={{
                                    backgroundColor: isDiagonal
                                      ? `rgba(45, 212, 191, ${intensity})`
                                      : `rgba(239, 68, 68, ${intensity})`,
                                  }}
                                  className="rounded-md border border-[var(--border-subtle)] p-3 text-center space-y-0.5"
                                >
                                  <div className="text-[10px] font-mono-tech uppercase tracking-wider text-[var(--text-secondary)]">
                                    {cell.role}
                                  </div>
                                  <div className="text-base font-semibold font-mono-tech text-[var(--text-primary)]">
                                    {cell.displayValue}
                                  </div>
                                  <div className="text-[10px] font-mono-tech text-[var(--text-secondary)]">
                                    {viewMode === "counts"
                                      ? cell.normalized === null
                                        ? "Row %: Unavailable"
                                        : `Row %: ${(cell.normalized * 100).toFixed(1)}%`
                                      : `Count: ${formatInteger(cell.count)}`}
                                  </div>
                                </div>
                              </td>
                            );
                          })}
                          <td className="p-2.5 text-right font-mono-tech text-[var(--text-secondary)]">
                            {formatInteger(rowTotal)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono-tech text-[var(--text-secondary)]">
                <span>
                  Eligible labeled samples:{" "}
                  {formatInteger(activeBatch.eligible_count)}
                </span>
                <span>
                  Raw [[TN, FP], [FN, TP]]: [[{activeBatch.tn}, {activeBatch.fp}], [
                  {activeBatch.fn}, {activeBatch.tp}]]
                </span>
              </div>
            </div>
          );
        })()
      )}
      </SectionCard>
    </div>
  );
}
