"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import type { Paginated } from "@/lib/api/types";
import { dateLabel, timestampIn, zoneLabel } from "@/lib/timezone";
import { Button } from "@/components/ui/button";
import { Pagination } from "@/components/shared/pagination";

const labels = {
  waiting: "Menunggu sinkronisasi",
  review: "Perlu tinjauan",
  manual: "Lewat batas · Verifikasi manual",
};
type Entry = {
  employee_name: string;
  office_name: string;
  office_timezone: string;
  workday: string;
  event_type: string;
  seen_at: string;
  capture_at: string | null;
  state: keyof typeof labels;
  case_id: string | null;
};
const path = "attendance/sync/queue";

export function SyncQueue({ officeId }: { officeId?: string }) {
  const { session } = useSession();
  const [open, setOpen] = useState(false);
  const scope = session?.permissions;
  if (
    !scope?.roles?.some((r) =>
      ["super_admin", "hr_admin", "supervisor"].includes(r),
    )
  )
    return null;
  return (
    <section className="rounded-lg border bg-white p-4">
      <Button
        variant="outline"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        Antrean sinkronisasi
      </Button>
      {open && (
        <Cases
          key={JSON.stringify([scope.user_id, scope.organization_id, officeId])}
          officeId={officeId}
        />
      )}
    </section>
  );
}

function Cases({ officeId }: { officeId?: string }) {
  const { session } = useSession();
  const [page, setPage] = useState(1);
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["attendance-sync", session?.permissions, officeId, page],
    queryFn: () =>
      api.get<Paginated<Entry>>(path, {
        params: { page, page_size: 10, office_id: officeId || undefined },
      }),
    retry: false,
    refetchInterval: 60000,
  });
  const submit = useMutation({
    mutationFn: ({ id, form }: { id: string; form: FormData }) =>
      api.post(path + "/" + id + "/manual", {
        ...Object.fromEntries(form),
        identity_verified: form.has("identity_verified"),
      }),
    onSuccess: async () => {
      setPage(1);
      await Promise.all(
        [
          "attendance-sync",
          "attendance-patterns",
          "attendance-matrix",
          "attendance-records",
          "dashboard-summary",
        ].map((k) => client.invalidateQueries({ queryKey: [k] })),
      );
    },
  });
  return (
    <div className="mt-3 space-y-3 text-sm">
      <p>
        Semua tanggal dan layanan dalam cakupan lokasi Anda. Izin luring terbuka
        belum membuktikan ada data di perangkat. Jangan menetapkan alpa selama
        pemeriksaan.
      </p>
      <Button
        size="sm"
        variant="outline"
        disabled={query.isFetching}
        onClick={() => void query.refetch()}
      >
        Muat ulang antrean
      </Button>
      {submit.isSuccess && (
        <p role="status">Bukti diajukan untuk tinjauan HR independen.</p>
      )}
      {submit.isError && <p role="alert">{submit.error.message}</p>}
      {query.isPending ? (
        <p role="status">Memuat antrean…</p>
      ) : query.isError ? (
        <p role="alert">Antrean tidak dapat dimuat. {query.error.message}</p>
      ) : (
        <>
          {!query.data.items.length && (
            <p>Tidak ada antrean yang diketahui server pada halaman ini.</p>
          )}
          {query.data.items.map((item, index) => {
            const id = item.case_id;
            const zone = item.office_timezone;
            const at = timestampIn(zone).format(
              new Date(item.capture_at ?? item.seen_at),
            );
            return (
              <article
                key={id ?? item.seen_at + index}
                className="space-y-1 rounded border p-3"
              >
                <h3 className="font-semibold">
                  {item.employee_name} · {item.office_name}
                </h3>
                <p>
                  {item.event_type === "check_in" ? "Masuk" : "Pulang"} ·
                  Tanggal bertugas {dateLabel(item.workday)} ·{" "}
                  {labels[item.state]}
                </p>
                <p>
                  {item.capture_at
                    ? "Waktu kejadian"
                    : item.state === "waiting"
                      ? "Izin diterbitkan"
                      : "Diterima server"}{" "}
                  {at} {zoneLabel(zone)}
                </p>
                {item.state === "waiting" && (
                  <p>
                    Jika bukti masih tersimpan, sambungkan kembali perangkat
                    asal dan kirim ulang pengajuan yang sama.
                  </p>
                )}
                {item.state === "manual" &&
                  (!id ? (
                    <p>
                      Hubungi HR untuk memeriksa penugasan sebelum melanjutkan.
                    </p>
                  ) : (
                    <details>
                      <summary className="cursor-pointer py-2 font-medium">
                        Ajukan verifikasi manual
                      </summary>
                      <form
                        className="grid max-w-xl gap-3 [&_textarea]:w-full [&_textarea]:rounded [&_textarea]:border [&_textarea]:p-2"
                        onSubmit={(e) => {
                          e.preventDefault();
                          submit.mutate({
                            id,
                            form: new FormData(e.currentTarget),
                          });
                        }}
                      >
                        <label>
                          Cara pemeriksaan identitas{" "}
                          <select
                            name="identity_check"
                            required
                            defaultValue=""
                          >
                            <option value="">Pilih metode</option>
                            <option value="employee_badge">
                              Kartu karyawan
                            </option>
                            <option value="in_person_roster">
                              Tatap muka dan daftar tugas
                            </option>
                          </select>
                        </label>
                        <label>
                          <input
                            name="identity_verified"
                            type="checkbox"
                            required
                          />{" "}
                          Saya telah memeriksa identitas personel ini.
                        </label>
                        <label>
                          Alasan keterlambatan
                          <textarea
                            required
                            minLength={5}
                            maxLength={500}
                            name="reason"
                          />
                        </label>
                        <label>
                          Bukti pendukung tanpa data sensitif
                          <textarea
                            required
                            minLength={10}
                            maxLength={1000}
                            name="evidence"
                          />
                        </label>
                        <Button disabled={submit.isPending}>
                          {submit.isPending ? "Mengirim…" : "Ajukan ke HR"}
                        </Button>
                      </form>
                    </details>
                  ))}
              </article>
            );
          })}
          <Pagination page={page} onPageChange={setPage} result={query.data} />
        </>
      )}
    </div>
  );
}
