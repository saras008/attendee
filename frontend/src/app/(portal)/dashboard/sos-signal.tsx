import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { accessDenied } from "./model";
import { api } from "@/lib/api/client";

type Signal = { active_office_ids?: string[]; active: number; latest_received_at: string | null; checked_at: string };

type SignalScope = {
  scopeKey: unknown[];
  params: { office_id?: string; organization_id?: string; service_line?: string };
};
type Clock = { formatter: Intl.DateTimeFormat; zone: string };

export function useSosSignal({ scopeKey, params }: SignalScope, enabled = true) {
  return useQuery({
    queryKey: ["dashboard-sos", ...scopeKey],
    queryFn: ({ signal }) => api.get<Signal>("admin/dashboard/sos", { params, signal }),
    refetchInterval: 3_000,
    retry: false,
    enabled,
  });
}

export function SosSignal({ formatter, zone, ...scope }: SignalScope & Clock) {
  const query = useSosSignal(scope);
  return <SosStatus query={query} formatter={formatter} zone={zone} />;
}

export function SosStatus({ query, formatter, zone }: Clock & { query: ReturnType<typeof useSosSignal> }) {
  const [alarm, setAlarm] = useState<AudioContext | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const denied = accessDenied(query.error);
  const snapshot = denied ? undefined : query.data;
  const incident = snapshot?.active ? snapshot.latest_received_at : null;
  useEffect(() => () => { void alarm?.close(); }, [alarm]);
  useEffect(() => {
    if (!incident || !alarm || alarm.state !== "running") return;
    const tone = alarm.createOscillator();
    const volume = alarm.createGain();
    const now = alarm.currentTime;
    tone.frequency.value = 880;
    volume.gain.setValueAtTime(0.06, now);
    volume.gain.exponentialRampToValueAtTime(0.001, now + 0.45);
    tone.connect(volume).connect(alarm.destination);
    tone.start(now);
    tone.stop(now + 0.45);
  }, [alarm, incident]);

  async function toggleAlarm() {
    if (alarm) { setAlarm(null); return; }
    try {
      const context = new AudioContext();
      await context.resume();
      setAlarm(context);
      setUnavailable(false);
    } catch {
      setUnavailable(true);
    }
  }
  const stale = query.isError || query.isPaused;
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-ops-muted">
      {stale && <strong role="alert" className="text-red-800">Pembaruan SOS terhenti. Periksa pusat komando.</strong>}
      {snapshot && snapshot.active > 0 && (
        <strong role="alert" className="rounded border border-red-400 bg-red-50 px-3 py-2 text-sm text-red-900">
          {snapshot.active} SOS aktif
          {snapshot.latest_received_at && ` · Terakhir diterima server ${formatter.format(new Date(snapshot.latest_received_at))} ${zone}`}
        </strong>
      )}
      <button type="button" aria-pressed={!!alarm} className="rounded border border-line bg-white px-2 py-1 font-medium text-ink"
        onClick={toggleAlarm}>Suara SOS · {alarm ? "Aktif" : "Nonaktif"}</button>
      {unavailable && <span role="status">Peramban tidak dapat mengaktifkan suara SOS.</span>}
      {snapshot && <span>SOS diperiksa {formatter.format(new Date(snapshot.checked_at))} {zone}</span>}
    </div>
  );
}
