"use client";

import { ChevronRight, LayoutDashboard } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { dashboardHref, type DashboardFilters } from "@/lib/dashboard-context";

export function DashboardBreadcrumb({ current }: { current: string }) {
  const params = useSearchParams();
  if (params.get("from") !== "dashboard") return null;
  const filters: DashboardFilters = {
    organizationId: params.get("organization_id") ?? "",
    officeId: params.get("office_id") ?? "",
    dateFrom: params.get("date_from") ?? "",
    dateTo: params.get("date_to") ?? "",
    trendRange:
      params.get("trend_range") === "30"
        ? "30"
        : params.get("trend_range") === "custom"
          ? "custom"
          : "7",
  };
  return (
    <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-xs text-muted-foreground">
      <Link href={dashboardHref(filters)} className="inline-flex items-center gap-1 hover:text-foreground">
        <LayoutDashboard className="size-3.5" /> Kembali ke ringkasan
      </Link>
      <ChevronRight className="size-3.5" aria-hidden="true" />
      <span className="text-foreground">{current}</span>
    </nav>
  );
}
