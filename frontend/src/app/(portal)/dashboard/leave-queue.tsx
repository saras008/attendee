"use client";

import { CircleCheck } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { dateLabel, timestampIn } from "@/lib/timezone";
import { toQueryString } from "@/lib/utils";

import { leaveLabels, number, type Summary } from "./model";

export function LeaveQueueCard({ data, zone }: { data: Pick<Summary, "leave_queue" | "leave_pending">; zone: string }) {
  const formatter = timestampIn(zone);
  return (
    <Card className="ops-panel">
      <CardHeader className="flex-row items-start justify-between gap-3">
        <div className="space-y-1.5">
          <CardTitle>Persetujuan cuti, izin, dan sakit</CardTitle>
          {data.leave_pending != null && data.leave_pending > 0 && (
            <CardDescription>{number.format(data.leave_pending)} pengajuan siap ditinjau</CardDescription>
          )}
        </div>
        {data.leave_pending === 0 && <CircleCheck aria-hidden="true" className="size-5 shrink-0 text-jade" />}
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {data.leave_queue.length > 0 && (
          <ul aria-label="Pengajuan menunggu persetujuan" className="divide-y divide-line-soft">
            {data.leave_queue.map((item) => (
              <li className="flex items-start justify-between gap-3 py-3 first:pt-0" key={item.id}>
                <div className="min-w-0 space-y-1">
                  <p className="font-semibold text-ink">{item.employee_name}</p>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant={item.leave_type === "sick" ? "warning" : item.leave_type === "permission" ? "info" : "default"}
                      className="rounded-[3px] px-2 py-0.5 text-[11px]">
                      {leaveLabels[item.leave_type] ?? item.leave_type}
                    </Badge>
                    {item.start_date && item.end_date && <span className="text-xs text-ops-muted">
                      {dateLabel(item.start_date)}{item.end_date !== item.start_date && `–${dateLabel(item.end_date)}`}
                    </span>}
                  </div>
                  <p className="text-[11px] text-ops-muted">
                    {item.stage === "hr" ? "Menunggu HRD" : "Menunggu Atasan"} · {formatter.format(new Date(item.queued_at))}
                  </p>
                </div>
                <Link className="shrink-0 text-xs font-semibold text-primary underline-offset-4 hover:underline"
                  aria-label={`Tinjau pengajuan ${item.employee_name}`}
                  href={`/leave${toQueryString({ stage: item.stage, request: item.id })}`}>Tinjau</Link>
              </li>
            ))}
          </ul>
        )}
        {data.leave_pending != null && data.leave_pending > 0 && (
          <Link href="/leave" className="inline-flex text-xs font-semibold text-primary underline-offset-4 hover:underline">
            Lihat semua pengajuan menunggu
          </Link>
        )}
        {data.leave_pending === 0 && (
          <div className="rounded-[3px] border border-[#c7ddd4] bg-jade-soft px-4 py-4 text-[#145443]">
            <p className="font-semibold text-ink">Antrean persetujuan kosong</p>
            <p className="mt-1 text-xs leading-5 text-[#2b6152]">Tidak ada pengajuan cuti, izin, atau sakit yang menunggu tinjauan Anda.</p>
          </div>
        )}
        {data.leave_pending == null && <p className="text-sm text-ops-muted">Antrean persetujuan tidak tersedia untuk cakupan ini.</p>}
      </CardContent>
    </Card>
  );
}
