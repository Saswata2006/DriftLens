import type { LucideIcon } from "lucide-react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Boxes,
  Compass,
  Gauge,
  History,
  Layers,
  LayoutDashboard,
  PlusCircle,
} from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  segment?: string;
  icon: LucideIcon;
  requiresRun?: boolean;
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    title: "WORKSPACE",
    items: [
      { label: "Overview", href: "/", icon: LayoutDashboard },
      { label: "New Monitoring Run", href: "/runs/new", icon: PlusCircle },
      { label: "Model Registry", href: "/models", icon: Boxes },
    ],
  },
  {
    title: "ANALYSIS",
    items: [
      { label: "Data Drift", href: "/drift", segment: "drift", icon: Activity, requiresRun: true },
      {
        label: "Model Performance",
        href: "/performance",
        segment: "performance",
        icon: BarChart3,
        requiresRun: true,
      },
      {
        label: "Silent Failures",
        href: "/failures",
        segment: "failures",
        icon: AlertTriangle,
        requiresRun: true,
      },
      {
        label: "Slice Debugger",
        href: "/slices",
        segment: "slices",
        icon: Layers,
        requiresRun: true,
      },
      {
        label: "Calibration",
        href: "/calibration",
        segment: "calibration",
        icon: Gauge,
        requiresRun: true,
      },
      {
        label: "Alert Center",
        href: "/alerts",
        segment: "alerts",
        icon: Bell,
        requiresRun: true,
      },
    ],
  },
  {
    title: "MONITORING",
    items: [{ label: "Run History", href: "/history", icon: History }],
  },
];

export function resolveNavHref(item: NavItem, selectedRunId: string | null): string | null {
  if (!item.requiresRun) return item.href;
  if (!selectedRunId || !item.segment) return null;
  return `/runs/${encodeURIComponent(selectedRunId)}/${item.segment}`;
}

export function getBreadcrumbTitle(pathname: string): string {
  if (pathname === "/") return "Overview";
  if (pathname === "/runs/new") return "New Monitoring Run";
  if (pathname === "/models") return "Model Registry";
  if (pathname === "/history") return "Run History";
  if (pathname.endsWith("/drift")) return "Data Drift";
  if (pathname.endsWith("/performance")) return "Model Performance";
  if (pathname.endsWith("/failures")) return "Silent Failures";
  if (pathname.endsWith("/slices")) return "Slice Debugger";
  if (pathname.endsWith("/calibration")) return "Calibration";
  if (pathname.endsWith("/alerts")) return "Alert Center";
  if (pathname.startsWith("/runs/") && pathname !== "/runs/new") return "Run Report";
  return "Workspace";
}

export { Compass };
