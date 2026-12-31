"use client";
import { TRIP_LABELS as labels } from "@/lib/operational-copy";
import { ContractFiles } from "../files";

import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api } from "@/lib/api/client";
import { PageHeader } from "@/components/shared/page-header";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";

type Portal = {
  outsourcing?: boolean;
  role: "viewer" | "operations" | "main";
  drivers: {
    employee_id: string;
    contract_id: string;
    office_id: string;
    name: string;
    site: string;
    status: string;
    reserve: boolean;
  }[];
  vehicles: string[];
  trips: { driver: string; plate: string; status: string; destination: string; purpose: string }[];
  overtime: { id: string; version: number; driver: string; date: string; minutes: number; reason?:string }[];
};

const section = "space-y-3 border-t pt-4";

export default function DriverPortal() {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const query = useQuery({
    queryKey: ["driver-portal"],
    queryFn: () => api.get<Portal>("driver/portal"),
    gcTime: 0,
    refetchInterval: 30000,
    retry: false,
  });
  const data = query.data;
  async function send(path: string, body: unknown, form: HTMLFormElement) {
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      await api.post(path, body);
      form.reset();
      await query.refetch();
      setMessage("Perubahan tersimpan.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Permintaan gagal.");
    } finally {
      setBusy(false);
    }
  }
  function order(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const d = data?.drivers.find((d) => d.employee_id + ":" + d.contract_id === f.get("assignment"));
    if (d)
      void send(
        "driver/orders",
        {
          employee_id: d.employee_id,
          contract_id: d.contract_id,
          office_id: d.office_id,
          route: { destination: f.get("destination"), purpose: f.get("purpose") },
        },
        e.currentTarget,
      );
  }
  if (query.isError)
    return (
      <p role="alert">
        {query.error.message} <Button onClick={() => query.refetch()}>Coba lagi</Button>
      </p>
    );
  if (!data) return <p aria-busy="true">Memuat Driver…</p>;
  return (
    <main className="space-y-6 text-sm">
      <PageHeader
        title="Driver"
        description={data.outsourcing ? "Kehadiran, lembur dan rekap kontrak Anda." : "Kehadiran dan perjalanan hari ini di lokasi Anda."}
        actions={
          <Link className="font-medium text-primary underline" href="/driver/reports">
            Buka laporan Driver
          </Link>
        }
      />
      {message && (
        <p className="sticky top-2 z-10 rounded-md border bg-card p-3" role="status">
          {message}
        </p>
      )}
      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <section className={section}>
          <h2 className="text-base font-semibold">Pengemudi</h2>
          {!data.drivers.length && <p>Belum ada pengemudi aktif.</p>}
          <ul className="divide-y">
            {data.drivers.map((d) => (
              <li
                key={d.employee_id + d.contract_id}
                className="flex items-center justify-between gap-2 py-3"
              >
                <div>
                  <strong>{d.name}</strong>
                  {d.reserve ? " · Cadangan" : ""}
                  <p className="text-muted-foreground">{d.site}</p>
                </div>
                <span className="rounded-md bg-muted px-2 py-1">{d.status}</span>
              </li>
            ))}
          </ul>
          {!data.outsourcing && <p>Kendaraan terdaftar · {data.vehicles.join(", ") || "Belum ada"}</p>}
        </section>
        {!data.outsourcing && data.role !== "viewer" && (
          <form className="space-y-3 rounded-xl border bg-card p-4" onSubmit={order}>
            <h2 className="font-semibold">Kirim order perjalanan</h2>
            <label className="block">
              Pengemudi dan lokasi
              <Select name="assignment" required>
                {data.drivers.map((d) => (
                  <option key={d.employee_id + d.contract_id} value={d.employee_id + ":" + d.contract_id}>
                    {d.name} · {d.site}
                  </option>
                ))}
              </Select>
            </label>
            <label className="block">
              Tujuan
              <Input required maxLength={250} name="destination" />
            </label>
            <label className="block">
              Keperluan
              <Input required maxLength={250} name="purpose" />
            </label>
            <Button disabled={busy || !data.drivers.length}>Kirim order</Button>
          </form>
        )}
      </div>
      {data.role === "main" && (
        <section className={section}>
          <h2 className="text-base font-semibold">Konfirmasi lembur</h2>
          {!data.overtime.length && <p>Tidak ada pengajuan yang menunggu konfirmasi.</p>}
          {data.overtime.map((o) => (
            <form
              key={o.id + o.version}
              className="flex flex-wrap items-center gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                const form = e.currentTarget,
                  f = new FormData(form);
                const action = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value");
                if (action === "reject" && !String(f.get("reason")).trim()) {
                  setMessage("Isi alasan penolakan.");
                  return;
                }
                void send(
                  "driver/portal/overtime/" + o.id,
                  { action, version: o.version, reason: f.get("reason") },
                  form,
                );
              }}
            >
              <span>
                {o.driver} · {o.date} · {o.minutes} menit {o.reason && " · " + o.reason}
              </span>
              <Input className="max-w-xs" name="reason" placeholder="Alasan jika ditolak" maxLength={500} />
              <Button value="confirm" disabled={busy}>
                Konfirmasi
              </Button>
              <Button value="reject" variant="outline" disabled={busy}>
                Tolak
              </Button>
            </form>
          ))}
        </section>
      )}
      {data.outsourcing && <ContractFiles drivers={data.drivers}/>}
      {!data.outsourcing && <section className={section}>
        <h2 className="text-base font-semibold">Perjalanan hari ini</h2>
        {!data.trips.length && <p>Belum ada perjalanan.</p>}
        {data.trips.map((t, i) => (
          <p key={i}>
            {t.driver} · {t.plate} · {t.destination} · {t.purpose} · {labels[t.status] ?? t.status}
          </p>
        ))}
      </section>}
    </main>
  );
}
