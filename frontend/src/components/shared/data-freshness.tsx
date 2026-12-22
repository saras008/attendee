"use client";

import { AlertTriangle, CheckCircle2, Clock3, LoaderCircle } from "lucide-react";
import { useState } from "react";

import { cn, formatDateTime } from "@/lib/utils";

export function DataFreshness({
  generatedAt,
  updatedAt,
  isFetching = false,
  isError = false,
  staleAfterMs = 60_000,
  className,
}: {
  generatedAt?: string | null;
  updatedAt?: number;
  isFetching?: boolean;
  isError?: boolean;
  staleAfterMs?: number;
  className?: string;
}) {
  const [now] = useState(() => Date.now());
  const timestamp = generatedAt ?? (updatedAt ? new Date(updatedAt).toISOString() : null);
  const stale = Boolean(updatedAt && now - updatedAt > staleAfterMs);
  const state = isFetching ? "loading" : isError ? "error" : stale ? "stale" : "current";
  const copy = {
    loading: "Sedang memperbarui",
    error: "Gagal diperbarui",
    stale: "Data mungkin tertinggal",
    current: "Data terkini",
  }[state];
  const Icon =
    state === "loading"
      ? LoaderCircle
      : state === "error" || state === "stale"
        ? AlertTriangle
        : CheckCircle2;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 text-xs",
        state === "error" && "text-red-700",
        state === "stale" && "text-amber-700",
        state === "current" && "text-emerald-700",
        state === "loading" && "text-muted-foreground",
        className,
      )}
      role="status"
      aria-live={isError ? "assertive" : "polite"}
    >
      <Icon className={cn("size-3.5", state === "loading" && "animate-spin")} aria-hidden="true" />
      {copy}
      {timestamp ? (
        <>
          <Clock3 className="ml-1 size-3.5 text-muted-foreground" aria-hidden="true" />
          <span className="text-muted-foreground">{formatDateTime(timestamp)}</span>
        </>
      ) : null}
    </span>
  );
}
