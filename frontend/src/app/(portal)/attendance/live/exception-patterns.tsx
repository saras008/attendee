"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { useSession } from "@/hooks/use-session";
import { dateLabel } from "@/lib/timezone";

const risks = {
  high: "Tinggi",
  medium: "Sedang",
  low: "Rendah",
  administrative: "Administratif",
};
const priorities = {
  technical: "Periksa gangguan teknis",
  priority: "Prioritas operasional",
  routine: "Rutin",
};
type Pattern = {
  office_id: string;
  office_name: string;
  category: string;
  label: string;
  risk: keyof typeof risks;
  urgency: keyof typeof priorities;
  reason: string;
  occurrences: number;
  affected_people: number;
  repeated_people: number;
  site_pattern: boolean;
};
type Filters = {
  date_from: string;
  date_to: string;
  office_id?: string;
  service_line?: string;
};

export function ExceptionPatterns({ filters }: { filters: Filters }) {
  const { session } = useSession();
  const [open, setOpen] = useState(false);
  const [span, setSpan] = useState(1);
  const [limits, setLimits] = useState({
    person_threshold: 3,
    site_threshold: 3,
  });
  const perms = session?.permissions;
  const allowed = !!perms?.roles.some((r) =>
    [
      "super_admin",
      "hr_admin",
      "office_admin",
      "supervisor",
      "auditor",
      "squad_leader",
      "bujp_admin",
      "korlap",
    ].includes(r),
  );
  const params = { ...filters, ...limits };
  const daily = filters.date_from === filters.date_to;
  if (daily && span > 1) {
    const start = new Date(filters.date_to + "T00:00:00Z");
    start.setUTCDate(start.getUTCDate() - span + 1);
    params.date_from = start.toISOString().slice(0, 10);
  }
  const result = useQuery({
    queryKey: ["attendance-patterns", perms, params],
    enabled: allowed && open,
    retry: false,
    queryFn: () =>
      api.get<{ items: Pattern[] }>("attendance/exception-patterns", {
        params,
      }),
  });
  if (!allowed) return null;
  return (
    <section className="space-y-3 rounded-lg border bg-white p-4 text-sm">
      <Button
        variant="outline"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        Pola pengecualian
      </Button>
      {open && (
        <>
          <p>
            {dateLabel(params.date_from)} – {dateLabel(filters.date_to)} ·
            Mengikuti lokasi dan layanan yang dipilih. Ambang hanya untuk
            pemeriksaan ini. Temuan tidak memicu sanksi atau pemotongan gaji.
          </p>
          {daily && (
            <label className="flex items-center gap-2">
              Rentang pemeriksaan
              <select
                className="rounded border p-2"
                value={span}
                onChange={(e) => setSpan(Number(e.target.value))}
              >
                <option value={1}>Tanggal terpilih</option>
                <option value={7}>7 hari hingga tanggal terpilih</option>
                <option value={30}>30 hari hingga tanggal terpilih</option>
              </select>
            </label>
          )}
          <p className="text-muted-foreground">
            Ambang personel menghitung jumlah kejadian pada orang yang sama.
            Ambang lokasi menghitung jumlah orang berbeda dalam kategori yang
            sama.
          </p>
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              setLimits({
                person_threshold: Number(data.get("person")),
                site_threshold: Number(data.get("site")),
              });
            }}
          >
            {(["person", "site"] as const).map((key) => (
              <label className="grid gap-1" key={key}>
                Ambang per {key === "person" ? "personel" : "lokasi"}
                <input
                  className="w-32 rounded border p-2"
                  name={key}
                  required
                  type="number"
                  min={2}
                  max={100}
                  defaultValue={
                    key === "person"
                      ? limits.person_threshold
                      : limits.site_threshold
                  }
                />
              </label>
            ))}
            <Button>Terapkan ambang</Button>
          </form>
          {result.isPending ? (
            <p role="status">Memeriksa pengecualian…</p>
          ) : result.isError ? (
            <div role="alert">
              Pola tidak dapat dimuat.{" "}
              <Button variant="outline" onClick={() => void result.refetch()}>
                Coba lagi
              </Button>
            </div>
          ) : !result.data.items.length ? (
            <p>Tidak ada pengecualian untuk cakupan ini.</p>
          ) : (
            <div className="grid gap-3 lg:grid-cols-2">
              {result.data.items.map((item) => (
                <article
                  key={item.office_id + ":" + item.category}
                  className="space-y-2 rounded border p-3"
                >
                  <h3 className="font-semibold">
                    {item.office_name} · {item.label}
                  </h3>
                  <div className="flex flex-wrap gap-2">
                    <span
                      className={
                        item.risk === "high"
                          ? "font-semibold text-red-800"
                          : "text-slate-700"
                      }
                    >
                      Risiko {risks[item.risk]}
                    </span>
                    <span className="rounded bg-blue-50 px-2 text-blue-900">
                      {priorities[item.urgency]}
                    </span>
                    {item.site_pattern && (
                      <span className="font-medium">Pola lokasi</span>
                    )}
                  </div>
                  <p>{item.reason}</p>
                  <p>
                    {item.occurrences} kejadian · {item.affected_people}{" "}
                    personel terdampak · {item.repeated_people} personel
                    berulang
                  </p>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
