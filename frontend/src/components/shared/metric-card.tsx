import { ArrowRight, type LucideIcon } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export const metricTones = {
  blue: "bg-blue-600 text-white",
  green: "bg-[#15803D] text-white",
  violet: "bg-[#6D28D9] text-white",
  orange: "bg-[#B45309] text-white",
} as const;

export function MetricCard({ icon: Icon, label, value, detail, tone, href, linkLabel, stacked = false, valueNote, className }: {
  icon: LucideIcon;
  label: string;
  value: string;
  detail?: string;
  tone: string;
  href?: string;
  linkLabel?: string;
  stacked?: boolean;
  valueNote?: ReactNode;
  className?: string;
}) {
  const content = stacked ? (
    <CardContent className="space-y-3 p-4">
      <div className="flex items-center gap-2">
        <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-full", tone)}>
          <Icon className="size-4" aria-hidden="true" />
        </span>
        <p className="flex-1 text-sm font-medium text-slate-800">{label}</p>
        {href && <ArrowRight className="size-4 shrink-0 text-slate-500" aria-hidden="true" />}
      </div>
      <div className="space-y-1">
        <div className="flex flex-wrap items-baseline gap-2">
          <p className="text-3xl font-bold tracking-tight tabular-nums text-slate-900">{value}</p>
          {valueNote}
        </div>
        {detail && <p className="text-xs text-slate-500">{detail}</p>}
      </div>
    </CardContent>
  ) : (
    <CardContent className="flex items-start gap-3 p-5">
      <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-full", tone)}>
        <Icon className="size-4" aria-hidden="true" />
      </span>
      <div className="min-w-0 flex-1 space-y-0.5">
        <p className="text-sm font-medium text-slate-600">{label}</p>
        <p className="text-2xl font-semibold tabular-nums text-slate-900">{value}</p>
        {detail && <p className="text-xs text-slate-500">{detail}</p>}
      </div>
      {href && <ArrowRight className="mt-0.5 size-4 shrink-0 text-blue-700" aria-hidden="true" />}
    </CardContent>
  );
  return (
    <Card className={cn("h-full border-slate-200 bg-white shadow-sm", className)}>
      {href ? (
        <Link href={href} aria-label={linkLabel} className="block h-full rounded-lg hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-blue-700">
          {content}
        </Link>
      ) : content}
    </Card>
  );
}
