"use client";

import type { LucideIcon } from "lucide-react";
import { CircleHelp } from "lucide-react";
import Link from "next/link";

import { Card, CardContent } from "@/components/ui/card";
import { cn, formatNumber } from "@/lib/utils";

interface StatCardProps {
  label: string;
  value: number | string;
  icon: LucideIcon;
  hint?: string;
  tone?: "default" | "success" | "warning" | "danger" | "info";
  href?: string;
  definition?: string;
}

const toneClass = {
  default: "bg-blue-600 text-white shadow-sm shadow-blue-600/20",
  success: "bg-emerald-600 text-white shadow-sm shadow-emerald-600/20",
  warning: "bg-amber-600 text-white shadow-sm shadow-amber-600/20",
  danger: "bg-red-600 text-white shadow-sm shadow-red-600/20",
  info: "bg-violet-700 text-white shadow-sm shadow-violet-700/20",
} as const;

export function StatCard({ label, value, icon: Icon, hint, tone = "default", href, definition }: StatCardProps) {
  const content = (
    <Card className={cn("h-full border-slate-200 shadow-sm transition-all", href && "hover:-translate-y-0.5 hover:border-blue-200 hover:shadow-md")}> 
      <CardContent className="p-5">
        <div className="flex items-start justify-between gap-3">
          <span className={cn("flex size-11 shrink-0 items-center justify-center rounded-full", toneClass[tone])}>
            <Icon className="size-5" aria-hidden="true" />
          </span>
          <div className="min-w-0 space-y-1">
            <p className="flex items-center gap-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
              {label}
              {definition ? (
                <span
                  className="inline-flex rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  title={definition}
                  aria-label={definition}
                  tabIndex={href ? undefined : 0}
                >
                  <CircleHelp className="size-3.5" aria-hidden="true" />
                </span>
              ) : null}
            </p>
            <p className="text-[1.75rem] font-bold tracking-[-0.04em] text-slate-900">{typeof value === "number" ? formatNumber(value) : value}</p>
            {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
          </div>
        </div>
      </CardContent>
    </Card>
  );
  if (!href) return content;
  return (
    <Link href={href} className="block rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" aria-label={`${label}: ${typeof value === "number" ? formatNumber(value) : value}. ${hint ?? ""} Buka detail`}>
      {content}
    </Link>
  );
}
