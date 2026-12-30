"use client";

import { Badge, type BadgeProps } from "@/components/ui/badge";
import type { DashboardRecentActivity } from "@/lib/api/types";
import { timestampIn } from "@/lib/timezone";

export function ActivityList({ items, zone }: { items: DashboardRecentActivity[]; zone: string }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">Tidak ada aktivitas pada periode ini.</p>;
  const formatter = timestampIn(zone);
  return (
    <ul aria-label="Daftar aktivitas" className="space-y-2">
      {items.map((item, index) => {
        const event = item.event_type === "check_in" ? "Absen Masuk" : item.event_type === "check_out"
          ? "Absen Pulang" : item.event_type.replaceAll("_", " ");
        const outcome: { label: string; tone: BadgeProps["variant"] } = item.status === "rejected" ? { label: "Ditolak", tone: "danger" }
          : item.status === "pending_review" ? { label: "Perlu ditinjau", tone: "warning" }
          : item.status === "cancelled" ? { label: "Dibatalkan", tone: "secondary" }
          : item.status === "present" || item.status === "late"
            ? { label: "Tercatat", tone: "success" }
            : { label: item.status?.replaceAll("_", " ") ?? "Status belum tersedia", tone: "secondary" };
        return (
          <li key={item.id ?? index} className="flex items-start gap-2.5 rounded-md bg-slate-100 px-3 py-2.5 text-sm hover:bg-slate-200/60">
            <span aria-hidden="true" className="flex size-7 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-[10px] font-semibold text-indigo-800">
              {item.employee_name?.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0]).join("").toLocaleUpperCase("id-ID") || "—"}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-start justify-between gap-1">
                <p className="font-semibold">{item.employee_name ?? "Petugas tidak diketahui"}</p>
                <Badge variant={outcome.tone}>{outcome.label}</Badge>
              </div>
              <p className="text-xs text-muted-foreground">{event} · {item.office_name ?? "Tanpa lokasi"}</p>
              {item.occurred_at && <time className="text-xs tabular-nums text-muted-foreground" dateTime={item.occurred_at}>
                {formatter.format(new Date(item.occurred_at))}
              </time>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
