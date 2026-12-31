import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";

type Signal = { active: number; latest_received_at: string | null; checked_at: string };

export function SosSignal({ scopeKey, params, formatter, zone }: {
  scopeKey: unknown[];
  params: { office_id?: string; organization_id?: string; service_line?: string };
  formatter: Intl.DateTimeFormat;
  zone: string;
}) {
  const query = useQuery({
    queryKey: ["dashboard-sos", ...scopeKey],
    queryFn: ({ signal }) => api.get<Signal>("admin/dashboard/sos", { params, signal }),
    refetchInterval: 3_000,
    retry: false,
  });
  const snapshot = query.data;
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
      {snapshot && <span>SOS diperiksa {formatter.format(new Date(snapshot.checked_at))} {zone}</span>}
    </div>
  );
}
