"use client";

import { AlertOctagon, ArrowRight, Clock3 } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TermHelp } from "@/components/shared/term-help";
import type { DashboardActionItem } from "@/lib/api/types";
import { type DashboardFilters, withDashboardContext } from "@/lib/dashboard-context";
import { cn, formatDateTime, formatNumber } from "@/lib/utils";

const severityLabel: Record<DashboardActionItem["severity"], string> = {
  critical: "Kritis",
  high: "Tinggi",
  medium: "Sedang",
  low: "Rendah",
};

const contextLabel: Record<DashboardActionItem["context"], string> = {
  current: "Backlog saat ini",
  snapshot: "Snapshot",
  period: "Periode terpilih",
};

function ageLabel(hours: number | null | undefined): string {
  if (hours == null) return "Usia belum tersedia";
  if (hours < 1) return "Baru terjadi";
  if (hours < 24) return `Paling lama ${hours} jam`;
  const days = Math.floor(hours / 24);
  return `Paling lama ${days} hari`;
}

export function ActionQueue({
  items,
  asOf,
  filters,
}: {
  items: DashboardActionItem[];
  asOf: string;
  filters?: DashboardFilters;
}) {
  const total = items.reduce((sum, item) => sum + item.count, 0);

  return (
    <section aria-labelledby="action-queue-heading" className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id="action-queue-heading" className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            Perlu ditindaklanjuti
          </h2>
          <p className="mt-1 text-xs text-muted-foreground">
            Backlog saat ini diperbarui {formatDateTime(asOf)}.
          </p>
        </div>
        <Badge variant={items.some((item) => item.severity === "critical") ? "danger" : "warning"}>
          {formatNumber(total)} item
        </Badge>
      </div>

      <Card className="overflow-hidden border-slate-200 shadow-sm">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <AlertOctagon className="size-4 text-amber-600" aria-hidden="true" />
            Prioritas berdasarkan risiko
          </CardTitle>
          <CardDescription>
            Item paling kritis dan paling lama ditempatkan di atas. Konteks waktu ditampilkan pada setiap baris.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {items.length ? (
            <ol className="divide-y">
              {items.map((item) => (
                <li key={item.key} className="group flex flex-col gap-3 rounded-lg py-3 first:pt-0 last:pb-0 hover:bg-slate-50/70 md:flex-row md:items-center md:px-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge
                        variant={
                          item.severity === "critical" || item.severity === "high"
                            ? "danger"
                            : item.severity === "medium"
                              ? "warning"
                              : "secondary"
                        }
                      >
                        {severityLabel[item.severity]}
                      </Badge>
                      <span className="text-xs text-muted-foreground">{contextLabel[item.context]}</span>
                    </div>
                    <p className="mt-1 font-medium">{item.title}</p>
                    <p className="mt-1 text-sm text-muted-foreground">{item.impact}</p>
                    <p
                      className={cn(
                        "mt-1 flex items-center gap-1 text-xs",
                        item.age_hours != null && item.age_hours >= 24 ? "text-amber-700" : "text-muted-foreground",
                      )}
                    >
                      <Clock3 className="size-3.5" aria-hidden="true" />
                      {ageLabel(item.age_hours)}
                      {item.oldest_at ? ` · sejak ${formatDateTime(item.oldest_at)}` : ""}
                    </p>
                  </div>
                  <div className="flex items-center justify-between gap-3 md:justify-end">
                    <div className="text-right">
                      <p className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">{formatNumber(item.count)}</p>
                      <p className="text-xs text-muted-foreground">item</p>
                    </div>
                    <Button asChild size="sm" variant={item.severity === "critical" ? "default" : "outline"}>
                      <Link href={filters ? withDashboardContext(item.href, filters) : item.href}>
                        Tinjau <ArrowRight className="size-3.5" aria-hidden="true" />
                      </Link>
                    </Button>
                  </div>
                </li>
              ))}
            </ol>
          ) : (
            <div className="rounded-md border border-dashed p-5 text-center">
              <p className="font-medium">Tidak ada item terbuka dalam cakupan ini</p>
              <p className="mt-1 text-sm text-muted-foreground">
                Gunakan <TermHelp term="roster" /> dan filter lokasi yang sesuai bila Anda mencari pekerjaan tertentu. Muat ulang dashboard bila data baru saja dikirim.
              </p>
            </div>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
