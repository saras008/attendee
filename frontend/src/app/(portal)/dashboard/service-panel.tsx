import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { SERVICE_LINE_LABELS } from "@/lib/operational-copy";
import { Button } from "@/components/ui/button";

type SiteService = {
  office_id: string;
  office_name: string;
  service_line: string;
  as_of: string | null;
  coverage: { filled: number; need: number; shortfall: number } | null;
};

export function useServices(
  scope: unknown[],
  office: string,
  org: string,
  enabled: boolean,
) {
  return useQuery({
    queryKey: ["dashboard-services", ...scope],
    enabled,
    retry: false,
    queryFn: ({ signal }) =>
      api.get<SiteService[]>("admin/dashboard/services", {
        params: {
          office_id: office || undefined,
          organization_id: org || undefined,
        },
        signal,
      }),
    refetchInterval: 60000,
  });
}

export function ServicePanel({
  query,
  service,
  onSelect,
  security,
  driver,
}: {
  security?: boolean;
  driver?: boolean;
  query: ReturnType<typeof useServices>;
  service: string;
  onSelect: (office: string, service: string) => void;
}) {
  const rows = query.data?.filter(
    (item) => !service || item.service_line === service,
  );
  return (
    <section
      aria-label="Layanan aktif"
      className="space-y-3 rounded border border-line bg-white p-4"
    >
      <h2 className="font-display text-xl font-semibold">Layanan aktif</h2>
      {query.isError ? (
        <p role="alert">
          Layanan tidak tersedia.{" "}
          <Button variant="link" onClick={() => query.refetch()}>
            Muat ulang
          </Button>
        </p>
      ) : query.isPending ? (
        <p>Memeriksa kontrak…</p>
      ) : !rows?.length ? (
        <p>Tidak ada kontrak aktif dalam cakupan ini.</p>
      ) : (
        <ul className="grid max-h-80 gap-2 overflow-auto sm:grid-cols-2 xl:grid-cols-3">
          {rows.map((item) => (
            <li key={item.office_id + item.service_line}>
              <button
                type="button"
                className="w-full rounded border border-line p-3 text-left hover:bg-paper-2"
                onClick={() => onSelect(item.office_id, item.service_line)}
              >
                <strong>
                  {SERVICE_LINE_LABELS[item.service_line]} · {item.office_name}
                </strong>
                <span className="block text-sm text-ops-muted">
                  {item.coverage && item.as_of
                    ? item.coverage.filled +
                      "/" +
                      item.coverage.need +
                      " terisi · " +
                      new Date(item.as_of).toLocaleString("id-ID")
                    : "Ringkasan shift belum tersedia"}
                </span>
              </button>
              {item.service_line === "security" && security && (
                <Link
                  className="inline-block py-2 text-sm text-primary underline"
                  href={
                    "/patrol/security?office_id=" +
                    encodeURIComponent(item.office_id)
                  }
                >
                  Buka pos dan insiden
                </Link>
              )}
              {item.service_line === "cleaning" && (
                <Link
                  className="inline-block py-2 text-sm text-primary underline"
                  href="/cleaning/areas"
                >
                  Buka area kebersihan
                </Link>
              )}
              {item.service_line === "driver" && driver && (
                <Link
                  className="inline-block py-2 text-sm text-primary underline"
                  href="/driver/dashboard"
                >
                  Buka dashboard Driver
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
