import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function PageHeader({
  title,
  description,
  actions,
  compact = false,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  compact?: boolean;
}) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <h1 className={cn("text-slate-900", compact ? "text-2xl font-semibold tracking-tight" : "text-[1.75rem] font-bold tracking-[-0.035em]")}>{title}</h1>
        {description ? <p className={cn("mt-1 max-w-3xl text-sm", compact ? "text-slate-600" : "leading-6 text-slate-500")}>{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
