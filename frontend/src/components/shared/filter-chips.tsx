import { X } from "lucide-react";

import type { DashboardFilters } from "@/lib/dashboard-context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function FilterChips({
  filters,
  onReset,
  organizationLabel,
  officeLabel,
}: {
  filters: DashboardFilters;
  onReset: () => void;
  organizationLabel?: string;
  officeLabel?: string;
}) {
  const hasScope = Boolean(filters.organizationId || filters.officeId);
  return (
    <div className="flex w-full flex-wrap items-center gap-2 text-xs" aria-label="Filter aktif">
      <span className="font-medium text-muted-foreground">Berlaku global:</span>
      <Badge variant="secondary">{organizationLabel ?? (filters.organizationId ? "Organisasi terpilih" : "Semua organisasi")}</Badge>
      <Badge variant="secondary">{officeLabel ?? (filters.officeId ? "Lokasi terpilih" : "Semua lokasi")}</Badge>
      <Badge variant="secondary">{filters.dateFrom}–{filters.dateTo}</Badge>
      <span className="text-muted-foreground">
        Grafik lokal tidak mengubah organisasi, lokasi, atau periode global.
      </span>
      {(hasScope || filters.trendRange === "custom") ? (
        <Button variant="ghost" size="sm" className="h-7 px-2" onClick={onReset}>
          <X className="size-3.5" /> Reset filter
        </Button>
      ) : null}
    </div>
  );
}
