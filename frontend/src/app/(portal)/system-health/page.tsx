"use client";

import { useQuery } from "@tanstack/react-query";
import { HeartPulse, RefreshCcw } from "lucide-react";

import { SystemHealthWidget } from "@/components/dashboard/system-health";
import { DataFreshness } from "@/components/shared/data-freshness";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { SystemHealthData } from "@/lib/api/types";

const overallLabels: Record<SystemHealthData["overall"], string> = {
  operational: "Beroperasi",
  degraded: "Terganggu",
  unavailable: "Tidak tersedia",
  unknown: "Belum lengkap",
};

export default function SystemHealthPage() {
  const query = useQuery({
    queryKey: ["system-health"],
    queryFn: () => api.get<SystemHealthData>(endpoints.dashboard.systemHealth),
    refetchInterval: 30_000,
    staleTime: 10_000,
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Kesehatan sistem"
        description="Pemeriksaan observabilitas teknis untuk Super Admin. Status hanya diklaim bila didukung hasil pemeriksaan backend."
        actions={
          <Button variant="outline" onClick={() => query.refetch()} disabled={query.isFetching}>
            <RefreshCcw className={query.isFetching ? "animate-spin" : ""} />
            Periksa ulang
          </Button>
        }
      />

      {query.isError ? (
        <Alert variant="destructive">
          <div className="space-y-2">
            <p>Halaman tidak dapat memperoleh pemeriksaan kesehatan terbaru.</p>
            <Button size="sm" variant="outline" onClick={() => query.refetch()}>Coba lagi</Button>
          </div>
        </Alert>
      ) : null}

      {query.isPending ? (
        <LoadingBlock label="Memeriksa layanan…" />
      ) : query.data ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card p-4">
            <div className="flex items-center gap-3">
              <span className="rounded-lg bg-muted p-2">
                <HeartPulse className="size-5" aria-hidden="true" />
              </span>
              <div>
                <p className="text-sm font-medium">Status keseluruhan</p>
                <Badge
                  variant={
                    query.data.overall === "operational"
                      ? "success"
                      : query.data.overall === "unavailable"
                        ? "danger"
                        : "warning"
                  }
                >
                  {overallLabels[query.data.overall]}
                </Badge>
              </div>
            </div>
            <DataFreshness
              generatedAt={query.data.generated_at}
              updatedAt={query.dataUpdatedAt}
              isFetching={query.isFetching}
              isError={query.isError}
              staleAfterMs={30_000}
            />
          </div>
          {query.data.signals.length ? (
            <SystemHealthWidget
              items={query.data.signals}
              title="Sinyal dependency"
              description="Unknown berarti belum ada pemeriksaan terpisah; status tersebut bukan klaim bahwa layanan beroperasi."
            />
          ) : (
            <EmptyState
              kind="configuration"
              title="Belum ada sinyal kesehatan"
              description="Tambahkan endpoint pemeriksaan dependency sebelum mengaktifkan pemantauan produksi."
              action={<Button variant="outline" onClick={() => query.refetch()}>Periksa ulang</Button>}
            />
          )}
        </>
      ) : null}
    </div>
  );
}
