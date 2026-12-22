"use client";

import { Clock3, MapPin, UserRound } from "lucide-react";

import { StatusBadge } from "@/components/shared/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback";
import type { DashboardRecentActivity } from "@/lib/api/types";
import { formatDateTime, titleize } from "@/lib/utils";

export function RecentAttendanceActivity({
  items,
  formatTimestamp = formatDateTime,
  periodLabel,
}: {
  items: DashboardRecentActivity[];
  formatTimestamp?: (value: string | null | undefined) => string;
  periodLabel?: string;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div>
          <CardTitle>Aktivitas kehadiran terbaru{periodLabel ? ` · ${periodLabel}` : ""}</CardTitle>
          <CardDescription>Check-in, check-out, dan kejadian kehadiran terbaru dalam cakupan Anda.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {items.length ? items.map((item, idx) => (
          <div key={item.id ?? idx} className="flex flex-col gap-2 rounded-md border p-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <p className="font-medium truncate">{item.employee_name ?? "Personel tidak diketahui"}</p>
                {item.employee_number ? <span className="text-xs text-muted-foreground">{item.employee_number}</span> : null}
                <StatusBadge value={item.event_type} />
                {item.status ? <StatusBadge value={item.status} /> : null}
              </div>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1"><UserRound className="size-3.5" />{titleize(item.event_type.replace(/_/g, " "))}</span>
                <span className="inline-flex items-center gap-1"><MapPin className="size-3.5" />{item.office_name ?? "Tanpa lokasi"}</span>
                <span className="inline-flex items-center gap-1"><Clock3 className="size-3.5" />{formatTimestamp(item.occurred_at)}</span>
              </div>
            </div>
          </div>
        )) : (
          <EmptyState
            kind="filtered"
            title="Tidak ada aktivitas pada periode ini"
            description="Perluas periode atau ubah lokasi untuk mencari masuk dan pulang lainnya."
          />
        )}
      </CardContent>
    </Card>
  );
}
