import { useState } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { SectionPayload } from "./model";

export function SectionFreshness({ label, query, formatter, zone }: {
  label: string;
  query: UseQueryResult<SectionPayload>;
  formatter: Intl.DateTimeFormat;
  zone: string;
}) {
  // TanStack failureCount is per fetch, whereas the warning spans polling cycles.
  const [history, setHistory] = useState({ errors: 0, streak: 0, success: 0 });
  const { errorUpdateCount, dataUpdatedAt, isError, isPaused } = query;
  if (history.errors !== errorUpdateCount || history.success !== dataUpdatedAt) {
    const previous = history.success === dataUpdatedAt ? history.streak : 0;
    setHistory({
      errors: errorUpdateCount, success: dataUpdatedAt,
      streak: isError ? previous + Math.max(0, errorUpdateCount - history.errors) : 0,
    });
  }
  const timestamp = dataUpdatedAt ? formatter.format(new Date(dataUpdatedAt)) + " " + zone : null;
  return <div className="min-w-0">
    <strong className="text-ink">{label}</strong>{" · "}
    {isError || isPaused ? <span className="text-amber-900">
      {timestamp ? "Pembaruan gagal. Data tertunda sejak " + timestamp : "Data tidak tersedia"}
    </span> : timestamp ?? "Memuat…"}
    {isError && history.streak >= 2 && <p role="alert" className="font-semibold text-red-800">
      {label} gagal diperbarui {history.streak} kali berturut-turut.
    </p>}
  </div>;
}
