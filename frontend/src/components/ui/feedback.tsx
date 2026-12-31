import {
  AlertTriangle,
  Database,
  FilterX,
  LoaderCircle,
  Settings2,
  ShieldX,
} from "lucide-react";
import type { HTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/utils";

export function Skeleton({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("animate-pulse rounded-md bg-muted", className)} {...props} />;
}

export function Alert({
  children,
  variant = "info",
  className,
}: {
  children: ReactNode;
  variant?: "info" | "warning" | "destructive";
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-3 rounded-md border p-4 text-sm",
        variant === "info" && "border-info/30 bg-info/5",
        variant === "warning" && "border-warning/30 bg-warning/5",
        variant === "destructive" && "border-destructive/30 bg-destructive/5",
        className,
      )}
    >
      <AlertTriangle
        className={cn(
          "mt-0.5 size-4 shrink-0",
          variant === "info" && "text-info",
          variant === "warning" && "text-warning",
          variant === "destructive" && "text-destructive",
        )}
      />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function LoadingBlock({ label = "Loading data…" }: { label?: string }) {
  return (
    <div aria-busy="true" className="flex min-h-40 items-center justify-center gap-2 text-sm text-muted-foreground">
      <LoaderCircle className="size-4 animate-spin" />
      {label}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  kind = "no_data",
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  kind?: "no_data" | "filtered" | "configuration" | "forbidden" | "error";
}) {
  const Icon =
    kind === "filtered"
      ? FilterX
      : kind === "configuration"
        ? Settings2
        : kind === "forbidden"
          ? ShieldX
          : kind === "error"
            ? AlertTriangle
            : Database;
  return (
    <div className="flex min-h-40 flex-col items-center justify-center gap-2 rounded-md border border-dashed p-8 text-center">
      <Icon className="size-6 text-muted-foreground" aria-hidden="true" />
      <p className="font-medium">{title}</p>
      {description ? <p className="max-w-md text-sm text-muted-foreground">{description}</p> : null}
      {action}
    </div>
  );
}
