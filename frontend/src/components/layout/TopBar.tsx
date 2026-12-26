"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ChevronRight, LogOut, Menu } from "lucide-react";
import { getApiBaseUrl } from "@/lib/api/client";
import { getBreadcrumbTitle } from "@/components/layout/navigation";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { ApiConnectionIndicator } from "@/components/shared/ApiConnectionIndicator";
import { ModelSelector } from "@/components/shared/ModelSelector";
import { RunSelector } from "@/components/shared/RunSelector";
import { Button } from "@/components/ui/Button";

export function TopBar({
  pathname,
  onOpenMobileMenu,
}: {
  pathname: string;
  onOpenMobileMenu: () => void;
}) {
  const pageTitle = getBreadcrumbTitle(pathname);
  const router = useRouter();
  const [logoutError, setLogoutError] = useState("");

  useEffect(() => {
    document.title = `${pageTitle} — DriftLens`;
  }, [pageTitle]);

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-app)]/95 backdrop-blur px-4">
      <div className="flex items-center gap-2.5 min-w-0">
        <Button
          variant="secondary"
          size="icon"
          className="md:hidden shrink-0"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          data-testid="mobile-menu-button"
        >
          <Menu className="h-4 w-4" aria-hidden="true" />
        </Button>

        <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs min-w-0">
          <span className="text-[var(--text-secondary)] hidden sm:inline">DriftLens</span>
          <ChevronRight
            className="h-3.5 w-3.5 text-[var(--text-muted)] hidden sm:inline shrink-0"
            aria-hidden="true"
          />
          <span className="font-semibold text-[var(--text-primary)] truncate">
            {pageTitle}
          </span>
        </nav>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <div className="hidden lg:flex items-center gap-2">
          <ModelSelector />
          <RunSelector />
        </div>
        <div className="hidden sm:block">
          <ApiConnectionIndicator compact />
        </div>
        <ThemeToggle />
        {logoutError && <span role="alert" className="text-xs text-[var(--status-critical)]">{logoutError}</span>}
        <Button
          variant="secondary"
          size="icon"
          aria-label="Log out"
          onClick={async () => {
            setLogoutError("");
            try {
              const session = await fetch(`${getApiBaseUrl()}/auth/session`, {
                credentials: "include",
                cache: "no-store",
              });
              if (session.status === 401) {
                router.replace("/login");
                return;
              }
              if (!session.ok) throw new Error("session unavailable");
              const { csrf_token } = (await session.json()) as { csrf_token: string };
              const logout = await fetch(`${getApiBaseUrl()}/auth/logout`, {
                method: "POST",
                credentials: "include",
                headers: { "X-CSRF-Token": csrf_token },
              });
              if (!logout.ok) throw new Error("logout failed");
              router.replace("/login");
              router.refresh();
            } catch {
              setLogoutError("Log out failed. Try again.");
            }
          }}
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>
    </header>
  );
}
