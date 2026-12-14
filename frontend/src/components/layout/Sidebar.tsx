"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { BrandMark } from "@/components/layout/BrandMark";
import { NAV_GROUPS, resolveNavHref } from "@/components/layout/navigation";
import { ApiConnectionIndicator } from "@/components/shared/ApiConnectionIndicator";
import { Button } from "@/components/ui/Button";
import { useWorkspace } from "@/providers/WorkspaceProvider";
import { cn } from "@/lib/utils/cn";

export function Sidebar({
  collapsed,
  onToggleCollapse,
}: {
  collapsed: boolean;
  onToggleCollapse: () => void;
}) {
  const pathname = usePathname();
  const { selectedRunId } = useWorkspace();

  return (
    <aside
      aria-label="Workspace navigation"
      className={cn(
        "hidden md:flex flex-col shrink-0 border-r border-[var(--border-subtle)] bg-[var(--bg-sidebar)] transition-[width] duration-150",
        collapsed ? "w-16" : "w-60"
      )}
    >
      {/* Brand header */}
      <div className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] px-3">
        <Link
          href="/"
          className="flex items-center gap-2.5 min-w-0 rounded-md px-1 py-1"
        >
          <BrandMark className="h-7 w-7 shrink-0" />
          {!collapsed ? (
            <div className="min-w-0">
              <div className="text-sm font-semibold tracking-tight text-[var(--text-primary)] truncate">
                DriftLens
              </div>
              <div className="text-[10px] font-mono-tech uppercase tracking-wider text-[var(--text-secondary)]">
                ML Observability
              </div>
            </div>
          ) : null}
        </Link>
        <Button
          variant="ghost"
          size="icon"
          onClick={onToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? (
            <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
          )}
        </Button>
      </div>

      {/* Navigation groups */}
      <nav aria-label="Primary navigation" className="flex-1 overflow-y-auto px-2 py-3 space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.title} className="space-y-1">
            {!collapsed ? (
              <div className="px-2.5 pb-1 text-[10px] font-semibold tracking-widest text-[var(--text-muted)] uppercase">
                {group.title}
              </div>
            ) : null}
            <ul className="space-y-0.5">
              {group.items.map((item) => {
                const resolvedHref = resolveNavHref(item, selectedRunId);
                const Icon = item.icon;
                const isActive =
                  resolvedHref !== null &&
                  (resolvedHref === "/"
                    ? pathname === "/"
                    : pathname === resolvedHref || pathname.startsWith(`${resolvedHref}/`));

                if (resolvedHref === null) {
                  return (
                    <li key={item.label}>
                      <span
                        aria-disabled="true"
                        title="Select or create a monitoring run first"
                        className={cn(
                          "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium text-[var(--text-muted)] opacity-60 cursor-not-allowed",
                          collapsed && "justify-center px-0"
                        )}
                      >
                        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                        {!collapsed ? <span className="truncate">{item.label}</span> : null}
                      </span>
                    </li>
                  );
                }

                return (
                  <li key={item.label}>
                    <Link
                      href={resolvedHref}
                      title={collapsed ? item.label : undefined}
                      aria-current={isActive ? "page" : undefined}
                      className={cn(
                        "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors",
                        collapsed && "justify-center px-0",
                        isActive
                          ? "bg-[var(--accent-primary-muted)] text-[var(--accent-primary)] border border-[var(--accent-primary)]/30"
                          : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                      )}
                    >
                      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                      {!collapsed ? <span className="truncate">{item.label}</span> : null}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}

        {!collapsed && !selectedRunId ? (
          <div className="mx-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-card)] p-2.5 text-[11px] text-[var(--text-secondary)] leading-relaxed">
            Analysis views unlock once a monitoring run is created and selected.
          </div>
        ) : null}
      </nav>

      {/* Footer connectivity */}
      <div className="border-t border-[var(--border-subtle)] p-2.5">
        {collapsed ? (
          <div className="flex justify-center">
            <ApiConnectionIndicator compact />
          </div>
        ) : (
          <ApiConnectionIndicator />
        )}
      </div>
    </aside>
  );
}
