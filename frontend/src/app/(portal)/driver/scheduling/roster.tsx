import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import type { Office } from "@/lib/api/types";

type Window = { planned_start: string; planned_end: string };
type Duty = Window & { id: string; employee_id: string; post_id: string; shift_id: string | null };
type Team = { team: { id: string; name: string; client: string | null; reserve: boolean; bko_approval?:boolean }[]; duties: Duty[] };
type Post = { id: string; name: string; service_line: string };

export function DriverRoster({ office, week }: { office: Office; week: string }) {
  const [day, setDay] = useState(week);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const params = { office_id: office.id, duty_date: day };
  const query = useQuery({
    queryKey: ["driver-roster", office.id, day],
    enabled: !!day,
    queryFn: async () => {
      const [team, posts, shifts] = await Promise.all([
        api.get<Team>("driver/organizations/" + office.organization_id + "/driver-roster", {
          params: { office_id: office.id, day },
        }),
        api.get<Post[]>("roster/posts", { params: { office_id: office.id, status: "active" } }),
        api.get<(Window & { id: string; label: string })[]>("roster/bko/shifts", { params }),
      ]);
      return { ...team, posts: posts.filter((p) => p.service_line === "driver"), shifts };
    },
  });
  const data = query.data;
  async function save(path: string, body: object) {
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      await api.post(path==="proposal"?"driver/files/bko":"roster/" + path, body);
      await query.refetch();
      setMessage(path==="proposal"?"Usulan dikirim ke PIC. Setelah disetujui, tetapkan pengganti di permintaan klien.":"Perubahan tersimpan.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Perubahan gagal disimpan.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="rounded-xl border bg-card p-4 text-sm">
      <summary className="cursor-pointer font-semibold">Penugasan lokasi dan pengganti Driver</summary>
      <label className="my-3 block max-w-xs">
        Tanggal tugas
        <Input type="date" value={day} onChange={(e) => setDay(e.target.value)} />
      </label>
      {message && (
        <p role="status" className="my-3">
          {message}
        </p>
      )}
      {query.error && <p role="alert">{query.error.message}</p>}
      {data && (
        <div className="space-y-4">
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              void save("posts", {
                office_id: office.id,
                service_line: "driver",
                name: f.get("name"),
                code: f.get("code"),
              });
            }}
          >
            <label>
              Nama pos Driver
              <Input name="name" required maxLength={150} />
            </label>
            <label>
              Kode pos
              <Input name="code" required maxLength={50} />
            </label>
            <Button variant="outline" disabled={busy}>
              Tambah pos
            </Button>
          </form>
          <form
            className="grid items-end gap-3 md:grid-cols-4"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              const shift = data.shifts.find((s) => s.id === f.get("shift"));
              if (shift)
                void save("assignments", {
                  ...params,
                  post_id: f.get("post"),
                  employee_id: f.get("employee"),
                  shift_id: shift.id,
                  planned_start: shift.planned_start,
                  planned_end: shift.planned_end,
                  service_line: "driver",
                });
            }}
          >
            <label>
              Pos
              <Select required name="post">
                {data.posts.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </label>
            <label>
              Pengemudi
              <Select required name="employee">
                {data.team.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                    {p.reserve ? " · Cadangan" : ""}
                  </option>
                ))}
              </Select>
            </label>
            <label>
              Shift
              <Select required name="shift">
                {data.shifts.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </Select>
            </label>
            <Button disabled={busy}>Tugaskan driver</Button>
          </form>
          {!data.duties.length && <p>Belum ada tugas lokasi yang bisa dialihkan pada tanggal ini.</p>}
          {data.duties.map((d) => {
            const owner = data.team.find((p) => p.id === d.employee_id);
            const choices = data.team.filter((p) => owner && p.client === owner.client && p.id !== owner.id);
            return (
              <form
                key={d.id}
                className="grid items-end gap-3 border-t pt-3 md:grid-cols-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  void save(owner?.bko_approval?"proposal":"bko", {
                    ...params,
                    post_id: d.post_id,
                    shift_id: d.shift_id,
                    planned_start: d.planned_start,
                    planned_end: d.planned_end,
                    replaces_employee_id: d.employee_id,
                    replacement_employee_id: f.get("replacement"),
                    reason: f.get("reason"),
                    idempotency_key: crypto.randomUUID(),
                  });
                }}
              >
                <p>
                  {owner?.name ?? "Penempatan berubah"} · {data.posts.find((p) => p.id === d.post_id)?.name}
                  <br />
                  {data.shifts.find((s) => s.id === d.shift_id)?.label}
                </p>
                <label>
                  Pengganti
                  <Select required name="replacement">
                    <option value="">Pilih pengganti</option>
                    {choices.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                        {p.reserve ? " · Cadangan" : ""}
                      </option>
                    ))}
                  </Select>
                </label>
                <label>
                  Alasan
                  <Input required name="reason" minLength={3} maxLength={1000} />
                </label>
                <Button disabled={!choices.length || busy}>{owner?.bko_approval?"Usulkan ke PIC":"Simpan BKO"}</Button>
              </form>
            );
          })}
        </div>
      )}
    </details>
  );
}
