import { useSession } from "@/hooks/use-session";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { LucideIcon } from "lucide-react";

export type Tone = "success" | "warning" | "primary" | "danger";

export const TONE_CLASS: Record<Tone, { icon: string; chip: string }> = {
  success: {
    icon: "bg-emerald-600 text-white",
    chip: "bg-emerald-100 text-emerald-800",
  },
  warning: {
    icon: "bg-amber-500 text-white",
    chip: "bg-amber-100 text-amber-800",
  },
  primary: {
    icon: "bg-blue-100 text-blue-800",
    chip: "bg-blue-100 text-blue-800",
  },
  danger: { icon: "bg-red-500 text-white", chip: "bg-red-100 text-red-700" },
};

export type Kpi = {
  onClick?: () => void;
  label: string;
  value: string;
  sub: string;
  icon: LucideIcon;
  tone: Tone;
};

export function KpiGrid({
  kpis,
  label = "Ringkasan KPI Laporan",
}: {
  kpis: Kpi[];
  label?: string;
}) {
  return (
    <section
      aria-label={label}
      className={cn(
        "grid grid-cols-1 gap-4 sm:grid-cols-2",
        kpis.length === 6 ? "lg:grid-cols-3 2xl:grid-cols-6" : "xl:grid-cols-4",
      )}
    >
      {kpis.map((kpi) => (
        <Card
          key={kpi.label}
          className="relative h-full rounded-md border-slate-200 shadow-sm"
        >
          <CardContent className="flex items-start gap-3 p-4">
            <span
              className={cn(
                "flex size-10 shrink-0 items-center justify-center rounded-full",
                TONE_CLASS[kpi.tone].icon,
              )}
            >
              <kpi.icon className="size-5" aria-hidden="true" />
            </span>
            {kpi.onClick && (
              <button
                type="button"
                className="absolute inset-0 rounded-md hover:ring-1 hover:ring-primary focus-visible:ring-2"
                aria-label={`Rincian ${kpi.label}`}
                onClick={kpi.onClick}
              />
            )}
            <div className="min-w-0 space-y-0.5">
              <p className="text-xs text-muted-foreground">{kpi.label}</p>
              <p className="font-headline text-2xl font-bold tabular-nums">
                {kpi.value}
              </p>
              <p className="text-xs text-muted-foreground">{kpi.sub}</p>
            </div>
          </CardContent>
        </Card>
      ))}
    </section>
  );
}

export function useReportScope() {
  const { session } = useSession();
  const p = session?.permissions;
  return [
    p?.user_id,
    p?.organization_ids,
    p?.office_ids,
    p?.roles,
    p?.permissions,
  ];
}
