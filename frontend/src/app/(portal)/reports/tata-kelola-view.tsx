"use client";

import { useReportScope } from "./shared";
import { useQuery } from "@tanstack/react-query";
import { Database, Fingerprint, Lock, ShieldCheck } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { GovernanceReportData } from "@/lib/api/types";

import { KpiGrid } from "./shared";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function TataKelolaView({ organizationId }: { organizationId: string }) {
  const scope = useReportScope();
  const query = useQuery({
    refetchOnWindowFocus: false,
    queryKey: ["reports", scope, "governance", organizationId],
    queryFn: () =>
      api.get<GovernanceReportData>(endpoints.reports.governance, {
        params: { organization_id: organizationId || undefined },
      }),
  });

  const data = query.data;
  const kpis = data
    ? [
        {
          label: "Akun & wewenang",
          value: String(data.access.total_accounts),
          sub: `${data.access.active_accounts} aktif · ${data.access.inactive_accounts} nonaktif`,
          icon: ShieldCheck,
          tone: "primary" as const,
        },
        {
          label: "Retensi bukti global",
          value: `${data.retention_policies.global_retention_days} hari`,
          sub: `${data.retention_policies.organizations_with_custom_policy} khusus · ${data.retention_policies.organizations_using_global_default} bawaan`,
          icon: Lock,
          tone: "primary" as const,
        },
        {
          label: "Bukti kehadiran",
          value: String(data.attendance_evidence.total_artifacts),
          sub: `${formatBytes(data.attendance_evidence.total_bytes)} · ${data.attendance_evidence.storage_backend}`,
          icon: Database,
          tone:
            data.attendance_evidence.expired_pending_prune > 0
              ? ("warning" as const)
              : ("success" as const),
        },
        {
          label: "Template biometrik aktif",
          value: String(data.biometrics.active_templates),
          sub: `${data.biometrics.pending_enrollments} pendaftaran tertunda`,
          icon: Fingerprint,
          tone: "primary" as const,
        },
      ]
    : [];

  return (
    <div className="space-y-5">
      <button
        className="text-sm text-primary"
        disabled={query.isFetching}
        onClick={() => void query.refetch()}
      >
        Muat ulang{" "}
        {data?.as_of ? "· " + new Date(data.as_of).toLocaleString("id-ID") : ""}
      </button>
      {query.isError ? (
        <Alert variant="destructive">
          {query.error instanceof ApiError
            ? query.error.message
            : "Laporan tata kelola tidak dapat dimuat."}
        </Alert>
      ) : null}
      {query.isPending ? <LoadingBlock label="Memuat tata kelola..." /> : null}

      {data ? (
        <>
          <KpiGrid kpis={kpis} label="Ringkasan KPI Tata Kelola" />

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card className="rounded-md border-slate-200 shadow-sm">
              <CardContent className="space-y-3 p-5">
                <h2 className="font-headline text-base font-semibold">
                  Bukti kehadiran & retensi
                </h2>
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-xs text-muted-foreground">
                      Kedaluwarsa menunggu pembersihan
                    </dt>
                    <dd className="font-medium tabular-nums">
                      {data.attendance_evidence.expired_pending_prune}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">
                      Kedaluwarsa dalam 7 hari
                    </dt>
                    <dd className="font-medium tabular-nums">
                      {data.attendance_evidence.expiring_within_7_days}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">
                      Tanpa tanggal kedaluwarsa
                    </dt>
                    <dd className="font-medium tabular-nums">
                      {data.attendance_evidence.missing_expiry}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">
                      Total organisasi
                    </dt>
                    <dd className="font-medium tabular-nums">
                      {data.retention_policies.organizations_total}
                    </dd>
                  </div>
                </dl>
              </CardContent>
            </Card>

            <Card className="rounded-md border-slate-200 shadow-sm">
              <CardContent className="space-y-3 p-5">
                <h2 className="font-headline text-base font-semibold">
                  Status template biometrik
                </h2>
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-xs text-muted-foreground">
                      Kedaluwarsa
                    </dt>
                    <dd className="font-medium tabular-nums">
                      {data.biometrics.expired_templates}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">
                      Aktif tanpa tanggal kedaluwarsa
                    </dt>
                    <dd className="font-medium tabular-nums">
                      {data.biometrics.active_templates_without_expiry}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">
                      Aktif melewati kedaluwarsa
                    </dt>
                    <dd className="font-medium tabular-nums">
                      {data.biometrics.active_templates_past_expiry}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted-foreground">
                      Hibah peran tercatat
                    </dt>
                    <dd className="font-medium tabular-nums">
                      {Object.values(data.access.role_grants_by_role).reduce(
                        (sum, count) => sum + count,
                        0,
                      )}
                    </dd>
                  </div>
                </dl>
              </CardContent>
            </Card>
          </div>

          <p className="text-xs text-muted-foreground">
            Telemetri cadangan/pemulihan, alur persetujuan & data subjek, serta
            integritas objek bukti belum dipantau. Tampilan ini hanya
            menampilkan agregat, tanpa kunci penyimpanan atau data biometrik
            mentah.
          </p>
        </>
      ) : null}
    </div>
  );
}
