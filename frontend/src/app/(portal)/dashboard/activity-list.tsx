"use client";

import { Badge, type BadgeProps } from "@/components/ui/badge";
import type { DashboardRecentActivity } from "@/lib/api/types";
import { timestampIn } from "@/lib/timezone";

export function ActivityList({ items, zone }: { items: DashboardRecentActivity[]; zone: string }) {
  if (!items.length) return <p className="text-sm text-ops-muted">Tidak ada aktivitas pada periode ini.</p>;
  const formatter = timestampIn(zone);
  return (
    <ul aria-label="Daftar aktivitas" className="divide-y divide-line-soft">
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
          <li key={item.id ?? index} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
            <span aria-hidden="true" className="flex size-8 shrink-0 items-center justify-center rounded-[3px] border border-[#c7ddd4] bg-jade-soft text-[11px] font-semibold text-jade">
              {item.employee_name?.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0]).join("").toLocaleUpperCase("id-ID") || "—"}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-start justify-between gap-1">
                <p className="font-semibold text-ink">{item.employee_name ?? "Petugas tidak diketahui"}</p>
                <Badge variant={outcome.tone} className="rounded-[3px] px-2 py-0.5 text-[11px] font-semibold">{outcome.label}</Badge>
              </div>
              <p className="mt-0.5 text-xs text-ops-muted">{event} · {item.office_name ?? "Tanpa lokasi"}</p>
              {item.occurred_at && <time className="text-[11px] tabular-nums text-ops-muted" dateTime={item.occurred_at}>
                {formatter.format(new Date(item.occurred_at))}
              </time>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
