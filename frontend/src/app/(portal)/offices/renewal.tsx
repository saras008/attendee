"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const actions = {
  review: "Simpan tinjauan",
  propose: "Ajukan perubahan",
  approve: "Setujui perubahan",
  reject: "Tolak perubahan",
};
type Plan = {
  end: string;
  reminders: number[];
  settlement_days: number;
  people: string[];
  open_duties: number;
  complaints: number;
  history: {
    action: keyof typeof actions;
    at: string;
    note: string;
    end: string;
    extend?: string;
    settlement_days?: number;
    document?: string;
  }[];
  pending: boolean;
  can_review: boolean;
  expired: boolean;
};

export function Renewal({ id, driver }: { id: string; driver: boolean }) {
  const [open, setOpen] = useState(false);
  const [propose, setPropose] = useState(false);
  const cache = useQueryClient();
  const path = "contract-renewals/" + id;
  const query = useQuery({
    queryKey: ["contract-renewals", id],
    queryFn: ({ signal }) => api.get<Plan>(path, { signal }),
    enabled: open,
    retry: false,
    gcTime: 0,
  });
  const save = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.post(path, payload),
    onSuccess: async () => {
      setPropose(false);
      await Promise.all(
        ["contract-renewals", "contract-terms", "site-clients"].map((key) =>
          cache.invalidateQueries({ queryKey: [key] }),
        ),
      );
    },
  });
  const data = query.data;
  return (
    <details
      onToggle={(e) => setOpen(e.currentTarget.open)}
      className="border-y py-3"
    >
      <summary className="cursor-pointer font-semibold">
        Perpanjangan dan penyelesaian
      </summary>
      {open &&
        (query.isError ? (
          <Button onClick={() => query.refetch()}>
            Gagal memuat. Coba lagi
          </Button>
        ) : !data || query.isFetching ? (
          <p>Memuat kontrak…</p>
        ) : (
          <div className="space-y-3 pt-2">
            <p>
              Berakhir {data.end} · {data.open_duties} tugas terbuka di lokasi ·{" "}
              {data.complaints} pengaduan kontrak belum selesai
            </p>
            <p>
              Periksa penempatan ulang{" "}
              {driver
                ? "Driver kontrak"
                : "tim layanan lokasi dari roster sejak H-30"}
              . {data.people.join(", ") || "Belum ada nama."}
            </p>
            <p>
              Periksa pekerjaan, pengaduan, rekap akhir dan penagihan. Hubungan
              kerja tidak berubah.
            </p>
            {data.history.map((h, i) => (
              <p key={i} className="border-l-2 pl-2">
                {h.at.slice(0, 10)} · {actions[h.action]} · {h.note}{" "}
                {h.document && " · " + h.document}{" "}
                {h.extend && " · Sampai " + h.extend}{" "}
                {h.settlement_days != null &&
                  " · Penyelesaian " + h.settlement_days + " hari"}
              </p>
            ))}
            {data.pending && !data.can_review ? (
              <p>Menunggu pemeriksa lain.</p>
            ) : (
              <form
                className="space-y-2"
                key={data.history.length}
                onSubmit={(e) => {
                  e.preventDefault();
                  const form = new FormData(e.currentTarget);
                  const action = (
                    (e.nativeEvent as SubmitEvent)
                      .submitter as HTMLButtonElement
                  )?.value;
                  if (!action) return;
                  const extra =
                    action === "review"
                      ? {
                          reminders: String(form.get("days"))
                            .split(",")
                            .map(Number),
                        }
                      : action === "propose"
                        ? {
                            extend: form.get("extend") || null,
                            document: form.get("document"),
                            settlement_days: driver
                              ? null
                              : Number(form.get("settlement")),
                          }
                        : {};
                  save.mutate({
                    action,
                    end: data.end,
                    revision: data.history.length,
                    note: form.get("note"),
                    ...extra,
                  });
                }}
              >
                {!data.pending && (
                  <>
                    {!data.expired && (
                      <label>
                        <input
                          type="checkbox"
                          checked={propose}
                          onChange={(e) => setPropose(e.target.checked)}
                        />{" "}
                        Ajukan perpanjangan atau ubah masa penyelesaian
                      </label>
                    )}
                    {propose ? (
                      <>
                        <label>
                          Akhir baru
                          <Input
                            type="date"
                            name="extend"
                            min={data.end}
                            required={driver}
                          />
                        </label>
                        {!driver && (
                          <label>
                            Masa penyelesaian (hari)
                            <Input
                              name="settlement"
                              type="number"
                              min={0}
                              max={365}
                              required
                              defaultValue={data.settlement_days}
                            />
                          </label>
                        )}
                        <label>
                          Referensi dokumen
                          <Input required name="document" maxLength={100} />
                        </label>
                      </>
                    ) : (
                      <label>
                        Pengingat H- (enam angka menurun, pisahkan dengan koma)
                        <Input
                          name="days"
                          required
                          defaultValue={data.reminders.join(",")}
                        />
                      </label>
                    )}
                  </>
                )}
                <label>
                  Catatan keputusan dan rencana tindak lanjut
                  <Input name="note" required minLength={3} maxLength={500} />
                </label>
                <div className="flex gap-2">
                  {(data.pending
                    ? (["approve", "reject"] as const)
                    : propose
                      ? (["propose"] as const)
                      : (["review"] as const)
                  ).map((key) => (
                    <Button
                      key={key}
                      value={key}
                      type="submit"
                      disabled={save.isPending}
                    >
                      {actions[key]}
                    </Button>
                  ))}
                </div>
                {save.isError && <p role="alert">{save.error.message}</p>}
              </form>
            )}
          </div>
        ))}
    </details>
  );
}
