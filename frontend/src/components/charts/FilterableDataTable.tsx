"use client";

import React, { useMemo, useState } from "react";
import { ArrowDownUp, Search } from "lucide-react";
import { DataTable, type DataTableColumn } from "@/components/shared/DataTable";
import { cn } from "@/lib/utils/cn";

export interface FilterSelectOption {
  label: string;
  value: string;
}

export interface SortOption<T> {
  key: string;
  label: string;
  compare: (a: T, b: T) => number;
}

export function FilterableDataTable<T>({
  rows,
  columns,
  rowKey,
  searchPlaceholder = "Search rows...",
  matchesSearch,
  filterLabel,
  filterOptions,
  matchesFilter,
  sortOptions,
  defaultSortKey,
  emptyMessage = "No matching records found.",
}: {
  rows: T[];
  columns: DataTableColumn<T>[];
  rowKey: (row: T) => string;
  searchPlaceholder?: string;
  matchesSearch?: (row: T, query: string) => boolean;
  filterLabel?: string;
  filterOptions?: FilterSelectOption[];
  matchesFilter?: (row: T, filterValue: string) => boolean;
  sortOptions?: SortOption<T>[];
  defaultSortKey?: string;
  emptyMessage?: string;
}) {
  const [search, setSearch] = useState("");
  const [filterVal, setFilterVal] = useState("all");
  const [sortKey, setSortKey] = useState<string>(
    defaultSortKey ?? sortOptions?.[0]?.key ?? ""
  );
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const processedRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = rows.filter((row) => {
      if (q && matchesSearch && !matchesSearch(row, q)) return false;
      if (filterVal !== "all" && matchesFilter && !matchesFilter(row, filterVal)) {
        return false;
      }
      return true;
    });

    if (sortOptions && sortKey) {
      const opt = sortOptions.find((s) => s.key === sortKey);
      if (opt) {
        list = [...list].sort((a, b) => {
          const base = opt.compare(a, b);
          return sortDir === "asc" ? base : -base;
        });
      }
    }

    return list;
  }, [rows, search, filterVal, sortKey, sortDir, matchesSearch, matchesFilter, sortOptions]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-2">
          {matchesSearch ? (
            <div className="relative">
              <Search
                className="h-3.5 w-3.5 text-[var(--text-muted)] absolute left-2.5 top-1/2 -translate-y-1/2"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label={searchPlaceholder}
                placeholder={searchPlaceholder}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="h-8 w-56 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] pl-8 pr-2.5 text-xs text-[var(--text-primary)]"
              />
            </div>
          ) : null}

          {filterOptions && matchesFilter ? (
            <label className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <span>{filterLabel ?? "Filter"}</span>
              <select
                aria-label={filterLabel ?? "Filter table"}
                value={filterVal}
                onChange={(e) => setFilterVal(e.target.value)}
                className="h-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 text-xs text-[var(--text-primary)]"
              >
                <option value="all">All ({rows.length})</option>
                {filterOptions.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {sortOptions && sortOptions.length > 0 ? (
            <div className="inline-flex items-center gap-1.5">
              <select
                aria-label="Sort by"
                value={sortKey}
                onChange={(e) => setSortKey(e.target.value)}
                className="h-8 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 text-xs text-[var(--text-primary)]"
              >
                {sortOptions.map((opt) => (
                  <option key={opt.key} value={opt.key}>
                    Sort: {opt.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                aria-label="Toggle sort direction"
                onClick={() =>
                  setSortDir((prev) => (prev === "asc" ? "desc" : "asc"))
                }
                className={cn(
                  "h-8 inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
                )}
              >
                <ArrowDownUp className="h-3.5 w-3.5" aria-hidden="true" />
                {sortDir === "asc" ? "Asc" : "Desc"}
              </button>
            </div>
          ) : null}
          <span className="text-[11px] font-mono-tech text-[var(--text-muted)]">
            Showing {processedRows.length} of {rows.length}
          </span>
        </div>
      </div>

      <DataTable
        columns={columns}
        rows={processedRows}
        rowKey={rowKey}
        emptyMessage={emptyMessage}
      />
    </div>
  );
}
