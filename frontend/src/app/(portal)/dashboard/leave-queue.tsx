"use client";

import { ArrowRight, CircleCheck } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { dateLabel, timestampIn } from "@/lib/timezone";
import { toQueryString } from "@/lib/utils";

import { leaveLabels, number, type Summary } from "./model";

export function LeaveQueueCard({ data, zone }: { data: Summary; zone: string }) {
  const formatter = timestampIn(zone);
  return (
    <Card className="border-slate-200 bg-white shadow-sm">
      <CardHeader className="flex-row items-start justify-between gap-3">
        <div className="space-y-1.5">
          <CardTitle>Persetujuan cuti, izin, dan sakit</CardTitle>
          {data.leave_pending != null && data.leave_pending > 0 && (
            <CardDescription>{number.format(data.leave_pending)} pengajuan siap ditinjau</CardDescription>
          )}
        </div>
        {data.leave_pending === 0 && <CircleCheck aria-hidden="true" className="size-5 shrink-0 text-emerald-700" />}
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        {data.leave_queue.length > 0 && (
          <ul aria-label="Pengajuan menunggu persetujuan" className="divide-y divide-slate-100">
            {data.leave_queue.map((item) => (
              <li className="flex items-start justify-between gap-3 py-3 first:pt-0" key={item.id}>
                <div className="min-w-0 space-y-1">
                  <p className="font-medium text-slate-900">{item.employee_name}</p>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant={item.leave_type === "sick" ? "warning" : item.leave_type === "permission" ? "info" : "default"}>
                      {leaveLabels[item.leave_type] ?? item.leave_type}
                    </Badge>
                    {item.start_date && item.end_date && <span className="text-xs text-slate-600">
                      {dateLabel(item.start_date)}{item.end_date !== item.start_date && `–${dateLabel(item.end_date)}`}
                    </span>}
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {item.stage === "hr" ? "Menunggu HRD" : "Menunggu Atasan"} · {formatter.format(new Date(item.queued_at))}
                  </p>
                </div>
                <Link className="shrink-0 font-medium text-blue-700 hover:underline"
                  aria-label={`Tinjau pengajuan ${item.employee_name}`}
                  href={`/leave${toQueryString({ stage: item.stage, request: item.id })}`}>Tinjau</Link>
              </li>
            ))}
          </ul>
        )}
        {data.leave_pending != null && data.leave_pending > 0 && (
          <Link href="/leave" className="inline-flex items-center gap-2 font-medium text-blue-700 hover:underline">
            Lihat semua pengajuan menunggu <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
        )}
        {data.leave_pending === 0 && (
          <div className="rounded-md bg-indigo-50 px-4 py-5 text-indigo-950">
            <p className="font-semibold">Antrean persetujuan kosong</p>
            <p className="mt-1 text-xs">Tidak ada pengajuan cuti, izin, atau sakit yang menunggu tinjauan Anda.</p>
          </div>
        )}
        {data.leave_pending == null && <p className="text-muted-foreground">Antrean persetujuan tidak tersedia untuk cakupan ini.</p>}
      </CardContent>
    </Card>
  );
}
