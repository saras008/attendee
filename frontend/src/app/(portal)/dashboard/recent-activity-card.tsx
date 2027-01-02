"use client";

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
  data: Pick<Summary, "recent_activity" | "activity_pages" | "snapshot_date" | "period_start">;
  zone: string;
  zoneText: string;
  activityPage: number | null;
  isPending: boolean;
  isError: boolean;
  onActivityPageChange: (page: number | null) => void;
  onRefetch: () => void;
}) {
  return (
    <Card className="ops-panel">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle>Aktivitas terbaru</CardTitle>
          {!isPending && data.recent_activity.some((item) => item.status === "rejected") && (
            <Badge variant="danger" className="rounded-[3px] px-2 py-0.5 text-[11px] font-semibold">
              {number.format(data.recent_activity.filter((item) => item.status === "rejected").length)} ditolak
            </Badge>
          )}
        </div>
        <CardDescription>{data.period_start ? `${dateLabel(data.period_start)}–` : "Hingga "}{dateLabel(data.snapshot_date)} · {zoneText}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {isPending ? <LoadingBlock label="Memuat aktivitas…" /> :
          activityPage != null && isError ? <Alert variant="warning" className="rounded-[4px]"><Button variant="link" className="h-auto px-0 text-primary" onClick={onRefetch}>Aktivitas gagal dimuat. Coba lagi</Button></Alert> :
          <ActivityList items={data.recent_activity} zone={zone} />}
        {activityPage == null ? (
          <Button variant="link" className="h-auto px-0 text-xs font-semibold text-primary" disabled={isPending} onClick={() => onActivityPageChange(1)}>Lihat semua aktivitas</Button>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="outline" className="h-8 rounded-[3px] border-line bg-white text-xs shadow-none hover:bg-paper-2"
              disabled={isPending || activityPage === 1} onClick={() => onActivityPageChange(activityPage - 1)}>Sebelumnya</Button>
            <Button size="sm" variant="outline" className="h-8 rounded-[3px] border-line bg-white text-xs shadow-none hover:bg-paper-2"
              disabled={isPending || activityPage >= (data.activity_pages ?? 0)} onClick={() => onActivityPageChange(activityPage + 1)}>Berikutnya</Button>
            <Button size="sm" variant="link" className="h-8 px-1 text-xs font-semibold text-primary" onClick={() => onActivityPageChange(null)}>Ringkas</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
