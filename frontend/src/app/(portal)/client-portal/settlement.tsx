"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";

type SettlementItem = {
  site: string;
  service: string;
  end: string;
  until: string;
  cases: { category: string; status: string; response: string | null }[];
};
export function Settlement({ scope }: { scope: string }) {
  const { data, isError, refetch } = useQuery({
    queryKey: ["portal-settlement", scope],
    queryFn: ({ signal }) =>
      api.get<SettlementItem[]>("contract-renewals/settlement", { signal }),
    retry: false,
    gcTime: 0,
    refetchInterval: 60000,
  });
  if (isError)
    return (
      <Button variant="outline" onClick={() => refetch()}>
        Penyelesaian gagal dimuat. Coba lagi
      </Button>
    );
  if (!data?.length) return null;
  return (
    <section className="my-4 space-y-2 rounded-xl border p-4">
      <h2 className="font-semibold">Penyelesaian kontrak</h2>
      {data.map((item, i) => (
        <div className="border-t py-2 text-sm" key={i}>
          <strong>
            {item.site} · {item.service}
          </strong>
          <p>
            Berakhir {item.end} · Akses terbatas hingga {item.until}
          </p>
          {item.cases.map((c, index) => (
            <p key={index}>
              Pengaduan {c.category} · {c.status}{" "}
              {c.response && " · " + c.response}
            </p>
          ))}
        </div>
      ))}
    </section>
  );
}
