"use client";

import React, { useState } from "react";
import { usePathname } from "next/navigation";
import { MobileDrawer } from "@/components/layout/MobileDrawer";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  if (pathname === "/login") {
    return <main id="main-content" className="min-h-screen bg-[var(--bg-app)]">{children}</main>;
  }

  return (
    <div className="min-h-screen w-full flex bg-[var(--bg-app)] text-[var(--text-primary)] overflow-x-hidden">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-[var(--accent-primary)] focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-[var(--accent-fg)]"
      >
        Skip to main content
      </a>
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
      />
      <MobileDrawer open={mobileMenuOpen} onClose={() => setMobileMenuOpen(false)} />

      <div className="flex flex-1 flex-col min-w-0">
        <TopBar
          pathname={pathname}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
        />
        <main
          id="main-content"
          tabIndex={-1}
          className="flex-1 p-4 md:p-6 max-w-[1440px] w-full mx-auto space-y-6 focus:outline-none"
        >
          {children}
        </main>
      </div>
    </div>
  );
}
