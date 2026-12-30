"use client";

import { ArrowRight } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { dateLabel } from "@/lib/timezone";

import { ActivityList } from "./activity-list";
import { number, type Summary } from "./model";

export function RecentActivityCard({
  data,
  zone,
  zoneText,
  activityPage,
  isPending,
  isError,
  onActivityPageChange,
  onRefetch,
}: {
  data: Summary;
  zone: string;
  zoneText: string;
  activityPage: number | null;
  isPending: boolean;
  isError: boolean;
  onActivityPageChange: (page: number | null) => void;
  onRefetch: () => void;
}) {
  return (
    <Card className="border-slate-200 bg-white shadow-sm">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>Aktivitas terbaru</CardTitle>
          {data.recent_activity.some((item) => item.status === "rejected") && <Badge variant="danger">
            {number.format(data.recent_activity.filter((item) => item.status === "rejected").length)} ditolak
          </Badge>}
        </div>
        <CardDescription>{dateLabel(data.period_start)}–{dateLabel(data.snapshot_date)} · {zoneText}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {activityPage != null && isPending ? <LoadingBlock label="Memuat aktivitas…" /> :
          activityPage != null && isError ? <Alert variant="warning"><Button variant="link" onClick={onRefetch}>Aktivitas gagal dimuat. Coba lagi</Button></Alert> :
          <ActivityList items={data.recent_activity} zone={zone} />}
        {activityPage == null ? (
          <Button variant="link" className="h-auto px-0 text-blue-700" onClick={() => onActivityPageChange(1)}>Lihat semua aktivitas <ArrowRight aria-hidden="true" className="size-4" /></Button>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="outline" disabled={activityPage === 1} onClick={() => onActivityPageChange(activityPage - 1)}>Sebelumnya</Button>
            <Button size="sm" variant="outline" disabled={activityPage >= (data.activity_pages ?? 0)} onClick={() => onActivityPageChange(activityPage + 1)}>Berikutnya</Button>
            <Button size="sm" variant="link" onClick={() => onActivityPageChange(null)}>Ringkas</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
