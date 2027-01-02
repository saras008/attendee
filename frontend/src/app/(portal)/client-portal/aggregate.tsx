"use client";
import { PortalPic } from "@/components/dashboard/portal-pic";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { ServiceComplaints } from "@/components/dashboard/service-complaints";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";

type Metrics = {
  service_line: "security" | "cleaning" | "manpower";
  need: number;
  filled: number;
  shortfall: number;
  replacement_bko: number;
  estimated: boolean;
  coverage_pct: number | null;
  verified_outputs: number;
  patrol_scan_count_today: number;
  security_incident_count_today: number;
  cleaning_area_assignment_count_today: number;
  cleaning_checklist_submission_count_today: number;
  cleaning_inspection_count_today: number;
  cleaning_open_issue_count: number;
};
type Overview = {
  access?: { pic_profile?: string; pic_delegate?: boolean };
  organization: { name: string };
  summary: { generated_at: string };
  sites: { office_id: string; office_name: string }[];
  services: { code: string; label: string }[];
  service_metrics: Metrics[];
};

export function AggregatePortal({
  scope,
  driver,
}: {
  scope: string;
  driver: boolean;
}) {
  const [office, setOffice] = useState("");
  const [line, setLine] = useState("");
  const query = useQuery({
    queryKey: ["portal-aggregate", scope, office],
    queryFn: ({ signal }) =>
      api.get<Overview>("/client-portal/overview", {
        signal,
        params: { office_id: office || undefined },
      }),
    retry: false,
    gcTime: 0,
    refetchInterval: 60_000,
    refetchOnWindowFocus: "always",
  });
  const data = query.isError ? undefined : query.data;
  const metrics = data?.service_metrics.filter(
    (m) => !line || m.service_line === line,
  );
  return (
    <main className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">
            {data?.organization.name ?? "Portal klien"}
          </h1>
          <p className="text-sm text-slate-600">
            Ringkasan kontrak aktif · Hanya baca
          </p>
        </div>
        {driver && (
          <Link
            className="text-sm text-teal-800 underline"
            href="/driver/portal"
          >
            Portal Driver
          </Link>
        )}
        <Button
          variant="outline"
          disabled={query.isFetching}
          onClick={() => query.refetch()}
        >
          Perbarui
        </Button>
      </header>
      {office && (
        <Button
          variant="outline"
          onClick={() => {
            setOffice("");
            setLine("");
          }}
        >
          Semua lokasi
        </Button>
      )}
      {query.isError ? (
        <p role="alert">
          Ringkasan tidak tersedia. Periksa akses kontrak atau coba lagi.
        </p>
      ) : !data ? (
        <p role="status">Memuat layanan…</p>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-3 text-sm">
            <label>
              Lokasi
              <select
                className="ops-field"
                value={office}
                onChange={(e) => {
                  setOffice(e.target.value);
                  setLine("");
                }}
              >
                {!office && <option value="">Semua lokasi</option>}
                {data.sites.map((s) => (
                  <option key={s.office_id} value={s.office_id}>
                    {s.office_name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Layanan
              <select
                className="ops-field"
                value={line}
                onChange={(e) => setLine(e.target.value)}
              >
                <option value="">Semua layanan</option>
                {data.services.map((s) => (
                  <option key={s.code} value={s.code}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
            <p>
              Diperbarui{" "}
              {new Date(data.summary.generated_at).toLocaleString("id-ID", {
                dateStyle: "medium",
                timeStyle: "short",
              })}{" "}
              · waktu perangkat
            </p>
          </div>
          <section
            aria-label="Pemenuhan shift berjalan"
            className="grid gap-4 lg:grid-cols-2"
          >
            {!metrics?.length && (
              <p>Layanan tidak tersedia untuk pilihan ini.</p>
            )}
            {metrics?.map((m) => (
              <article
                key={m.service_line}
                className="rounded-xl border bg-white p-5 space-y-3 text-sm"
              >
                <h2 className="text-lg font-semibold">
                  {data.services.find((s) => s.code === m.service_line)?.label}
                </h2>
                <p className="font-medium">
                  {m.coverage_pct === null
                    ? "Belum ada kebutuhan shift berjalan"
                    : m.coverage_pct + "% terpenuhi"}
                </p>
                <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {Object.entries({
                    Kebutuhan: m.need,
                    Terisi: m.filled,
                    Kekurangan: m.shortfall,
                    Pengganti: m.replacement_bko,
                  }).map(([k, v]) => (
                    <div key={k}>
                      <dt>{k}</dt>
                      <dd className="text-xl font-semibold">{v}</dd>
                    </div>
                  ))}
                </dl>
                {m.estimated && (
                  <p className="text-xs">
                    Kebutuhan mencakup perkiraan dari roster berjalan.
                  </p>
                )}
                <p className="border-t pt-3 font-medium">Aktivitas hari ini</p>
                {m.service_line === "security" && (
                  <p>
                    {m.patrol_scan_count_today} pemindaian patroli ·{" "}
                    {m.security_incident_count_today} insiden
                  </p>
                )}
                {m.service_line === "cleaning" && (
                  <p>
                    {m.cleaning_area_assignment_count_today} penugasan ·{" "}
                    {m.cleaning_checklist_submission_count_today} kiriman
                    checklist · {m.cleaning_inspection_count_today} inspeksi ·{" "}
                    {m.cleaning_open_issue_count} isu terbuka
                  </p>
                )}
                {m.service_line === "manpower" && (
                  <p>{m.verified_outputs} hasil kerja terverifikasi</p>
                )}
              </article>
            ))}
          </section>
          {data?.access?.pic_profile === "main" && (
            <PortalPic scope={scope} delegate={data.access.pic_delegate} />
          )}
          {!!metrics?.length && (
            <ServiceComplaints
              scopeKey={[scope]}
              officeId={office || undefined}
              serviceLine={line || undefined}
            />
          )}
        </>
      )}
    </main>
  );
}
