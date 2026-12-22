import { AlertTriangle, CheckCircle2, Clock3, HelpCircle } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { DashboardSystemHealth } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const iconByStatus = {
  operational: CheckCircle2,
  degraded: AlertTriangle,
  unavailable: AlertTriangle,
  unknown: HelpCircle,
} as const;
const toneByStatus = {
  operational: "text-emerald-600 bg-emerald-500/10",
  degraded: "text-amber-600 bg-amber-500/10",
  unavailable: "text-red-600 bg-red-500/10",
  unknown: "text-slate-500 bg-slate-500/10",
} as const;

const statusLabels: Record<DashboardSystemHealth["status"], string> = {
  operational: "Beroperasi",
  degraded: "Terganggu",
  unavailable: "Tidak tersedia",
  unknown: "Belum diketahui",
};

const signalLabels: Record<string, string> = {
  database: "Basis data",
  redis: "Pembatas permintaan",
  biometric_service: "Layanan verifikasi wajah",
  geofence: "Validasi lokasi",
  background_jobs: "Proses latar",
  offline_sync: "Sinkronisasi perangkat",
};

export function SystemHealthWidget({
  items,
  title = "Kondisi sistem",
  description = "Status hanya dinyatakan beroperasi atau terganggu jika didukung data backend.",
}: {
  items: DashboardSystemHealth[];
  title?: string;
  description?: string;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {items.map((item) => {
          const Icon = iconByStatus[item.status] ?? Clock3;
          return (
            <div key={item.key} className="flex items-start gap-3 rounded-md border p-3">
              <span className={cn("mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-md", toneByStatus[item.status])}>
                <Icon className="size-4" aria-hidden="true" />
              </span>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <p className="text-sm font-medium">{signalLabels[item.key] ?? item.label}</p>
                  <span className="text-xs text-muted-foreground">{statusLabels[item.status]}</span>
                </div>
                <p className="text-xs text-muted-foreground">
                  {item.checked_at ? `Diperiksa ${new Date(item.checked_at).toLocaleString("id-ID")}` : "Belum pernah diperiksa"}
                </p>
                {item.detail ? <p className="mt-1 text-xs text-muted-foreground">{item.detail}</p> : null}
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}
