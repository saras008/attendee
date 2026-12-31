import { timestampIn } from "@/lib/timezone";
import type { AttendanceRecord } from "@/lib/api/types";
import { STATUS_LABELS } from "@/lib/operational-copy";

export type Timeline = {
  events: { id: string; at: string; kind: string; status?: string; source?: string }[];
  corrections: { id: string; created_at: string; approval_status: string }[];
};

export type Review = {
  id: string;
  decision: string;
  comments: string | null;
  approval_level: string;
  approver_name?: string | null;
  created_at: string;
};

const events: Record<string, string> = {
  check_in: "Absen masuk", check_out: "Absen pulang",
  break_start: "Mulai istirahat", break_end: "Selesai istirahat",
};
const sources: Record<string, string> = {
  offline: "Luring", online: "Daring", mobile: "Mobile", emergency: "Darurat", manual: "Manual",
};

export function Chronology({ timeline, detail, reviews, attempts }: {
  timeline: Timeline;
  detail: AttendanceRecord;
  reviews: Review[];
  attempts: AttendanceRecord[];
}) {
  const clock = timestampIn(detail.office_timezone);
  const entries = [
    ...timeline.events.map(event => ({
      id: "event-" + event.id, at: event.at,
      label: [events[event.kind] ?? "Aktivitas kehadiran", event.source && sources[event.source],
        event.status === "synced" ? "Tersinkron" : event.status && STATUS_LABELS[event.status]].filter(Boolean).join(" · "),
    })),
    ...timeline.corrections.map(item => ({
      id: "correction-" + item.id, at: item.created_at,
      label: "Pengajuan koreksi · " + (STATUS_LABELS[item.approval_status] ?? "Status belum tersedia"),
    })),
    ...reviews.map(item => ({
      id: "review-" + item.id, at: item.created_at,
      label: "Tinjauan · " + (STATUS_LABELS[item.decision] ?? "Keputusan tercatat"),
    })),
    ...attempts.map(item => ({
      id: "attempt-" + item.id, at: item.occurred_at, label: "Percobaan ditolak",
    })),
  ].sort((left, right) => Date.parse(left.at) - Date.parse(right.at));

  if (!entries.length) return <p className="text-sm">Belum ada peristiwa tercatat.</p>;
  return (
    <ol aria-label="Kronologi penugasan" className="max-h-60 space-y-3 overflow-y-auto border-l pl-3 text-sm">
      {entries.map(entry => (
        <li key={entry.id}>
          <time className="block text-xs text-slate-600" dateTime={entry.at}>{clock.format(new Date(entry.at))}</time>
          {entry.label}
        </li>
      ))}
    </ol>
  );
}
