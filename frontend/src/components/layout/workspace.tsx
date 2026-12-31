"use client";
import { createContext, useContext, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Settings2 } from "lucide-react";
import { api } from "@/lib/api/client";
import {
  landing,
  menuFor,
  type Workspace,
  type Options,
} from "@/lib/workspace";
import { useSession } from "@/hooks/use-session";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";

export const WorkspaceContext = createContext<Options | undefined>(undefined);
export const useOptions = () => useContext(WorkspaceContext);
export function useWorkspace() {
  const { session } = useSession();
  const key = ["workspace", session?.user.id, session?.permissions];
  return useQuery({
    queryKey: key,
    queryFn: () => api.get<Workspace>("workspace"),
    enabled: !!session && !session.user.monitor_only,
    retry: false,
    refetchInterval: 60000,
  });
}
export function WorkspaceButton() {
  const { session } = useSession();
  const query = useWorkspace();
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  return (
    <Dialog
      open={open}
      onOpenChange={(value) => {
        setOpen(value);
        setSaved(false);
      }}
    >
      <DialogTrigger asChild>
        <Button
          size="icon"
          variant="ghost"
          aria-label="Preferensi dan pelimpahan"
        >
          <Settings2 />
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] max-w-[min(95vw,32rem)] overflow-y-auto">
        <DialogTitle>Ruang kerja pribadi</DialogTitle>
        <DialogDescription>
          Bahasa Indonesia · Peringatan kritis selalu aktif.
        </DialogDescription>
        {query.isError ? (
          <p role="alert">
            Preferensi gagal dimuat.{" "}
            <button onClick={() => void query.refetch()}>Coba lagi</button>
          </p>
        ) : query.data?.options && session ? (
          <>
            <Editor
              key={query.data.options.version}
              data={query.data}
              saved={setSaved}
            />
            {saved && <p role="status">Preferensi tersimpan.</p>}
            {!session.permissions.roles.includes("client_viewer") && (
              <Grants
                key={session.user.id}
                data={query.data}
                actor={session.user.id}
              />
            )}
          </>
        ) : (
          <p role="status">Memuat…</p>
        )}
      </DialogContent>
    </Dialog>
  );
}
const field = "w-full rounded border border-line bg-white p-2 text-sm";
function Editor({
  data,
  saved,
}: {
  data: Workspace;
  saved: (active: boolean) => void;
}) {
  const { session } = useSession();
  const client = useQueryClient();
  const pages = menuFor(session!.permissions);
  const [draft, set] = useState({
    ...data.options,
    home: landing(pages, data.options.home),
    favorites: data.options.favorites.filter((p) =>
      pages.some((i) => i.href === p),
    ),
  });
  const save = useMutation({
    mutationFn: () => api.put<Workspace>("workspace", draft),
    onSuccess: () => {
      saved(true);
      return client.invalidateQueries({ queryKey: ["workspace"] });
    },
  });
  return (
    <form
      onChange={() => saved(false)}
      className="grid gap-3 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        saved(false);
        save.mutate();
      }}
    >
      <label>
        Halaman awal
        <select
          className={field}
          value={draft.home}
          onChange={(e) => set({ ...draft, home: e.target.value })}
        >
          {pages.map((p) => (
            <option key={p.href} value={p.href}>
              {p.label}
            </option>
          ))}
        </select>
      </label>
      <details>
        <summary className="cursor-pointer">
          Favorit ({draft.favorites.length}/12)
        </summary>
        {pages.map((p) => (
          <label className="block py-1" key={p.href}>
            <input
              type="checkbox"
              checked={draft.favorites.includes(p.href)}
              onChange={(e) =>
                set({
                  ...draft,
                  favorites: e.target.checked
                    ? [...draft.favorites, p.href]
                    : draft.favorites.filter((f) => f !== p.href),
                })
              }
            />{" "}
            {p.label}
          </label>
        ))}
      </details>
      {data.sites.length > 0 && (
        <>
          <label>
            Lokasi awal di ringkasan dan daftar lokasi
            <select
              className={field}
              value={draft.office_id ?? ""}
              onChange={(e) =>
                set({ ...draft, office_id: e.target.value || null })
              }
            >
              <option value="">Semua lokasi</option>
              {data.sites.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Filter kontrak
            <select
              className={field}
              value={draft.contract}
              onChange={(e) =>
                set({
                  ...draft,
                  contract: e.target.value as Options["contract"],
                })
              }
            >
              <option value="">Semua</option>
              <option value="aktif">Aktif</option>
              <option value="perpanjangan">Perpanjangan</option>
              <option value="tanpa_kontrak">Tanpa kontrak</option>
            </select>
          </label>
        </>
      )}
      {(
        [
          ["compact", "Tabel ringkas"],
          ["hide_region", "Sembunyikan wilayah pada tabel lokasi"],
          ["summary_first", "Tampilkan cuti sebelum aktivitas"],
          ["tips", "Tampilkan pemberitahuan pelimpahan"],
        ] as const
      ).map(([k, label]) => (
        <label key={k}>
          <input
            type="checkbox"
            checked={draft[k]}
            onChange={(e) => set({ ...draft, [k]: e.target.checked })}
          />{" "}
          {label}
        </label>
      ))}
      <Button disabled={save.isPending}>
        {save.isPending ? "Menyimpan…" : "Simpan preferensi"}
      </Button>
      {save.isError && <p role="alert">{save.error.message}</p>}
    </form>
  );
}
type Grant = {
  id: string;
  reason: string;
  office_id: string;
  sender: string;
  recipient: string;
  approved: boolean;
  mine: boolean;
  can_review: boolean;
  starts: string;
  ends: string;
};
type Summary = {
  site_name: string;
  personnel_count: number;
  present_today: number;
};
function Grants({ data, actor }: { data: Workspace; actor: string }) {
  const client = useQueryClient();
  const key = ["site-grants", actor];
  const path = "workspace/grants";
  const list = useQuery({
    queryKey: key,
    queryFn: () => api.get<Grant[]>(path),
    refetchInterval: 15000,
  });
  const action = useMutation({
    mutationFn: ({ suffix = "", body }: { suffix?: string; body?: object }) =>
      api.post<Summary>(path + suffix, body),
    onSuccess: () => client.invalidateQueries({ queryKey: key }),
  });
  return (
    <section className="grid gap-3 border-t pt-3 text-sm">
      <h3 className="font-semibold">Pelimpahan ringkasan kehadiran</h3>
      <p className="break-all">ID akun saya · {actor}</p>
      {data.can_send && data.sites.length > 0 && (
        <details>
          <summary>Ajukan akses baca sementara</summary>
          <form
            className="grid gap-2 py-2"
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              const iso = (name: string) =>
                new Date(String(f.get(name))).toISOString();
              action.mutate({
                body: {
                  ...Object.fromEntries(f),
                  starts: iso("starts"),
                  ends: iso("ends"),
                },
              });
            }}
          >
            <label>
              Lokasi
              <select name="office_id" className={field}>
                {data.sites.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              ID akun penerima
              <input className={field} required name="recipient" />
            </label>
            <label>
              Mulai (waktu perangkat)
              <input
                className={field}
                required
                name="starts"
                type="datetime-local"
              />
            </label>
            <label>
              Sampai (waktu perangkat)
              <input
                className={field}
                required
                name="ends"
                type="datetime-local"
              />
            </label>
            <label>
              Alasan
              <input
                className={field}
                name="reason"
                required
                minLength={3}
                maxLength={300}
              />
            </label>
            <Button disabled={action.isPending}>Ajukan</Button>
          </form>
        </details>
      )}
      {list.isError ? (
        <p role="alert">Pelimpahan gagal dimuat.</p>
      ) : (
        list.data?.map((g) => {
          const button = (event: string, label: string) => (
            <Button
              size="sm"
              variant="outline"
              disabled={action.isPending}
              onClick={() =>
                action.mutate({ suffix: "/" + g.id + "/" + event })
              }
            >
              {label}
            </Button>
          );
          return (
            <article
              key={g.id}
              className="space-y-2 break-words rounded border p-3"
            >
              <strong>
                {data.sites.find((o) => o.id === g.office_id)?.name ??
                  g.office_id}
              </strong>
              <p>{g.reason}</p>
              <p>
                {new Date(g.starts).toLocaleString("id-ID")} –{" "}
                {new Date(g.ends).toLocaleString("id-ID")}
              </p>
              <p className="break-all">
                {g.sender} → {g.recipient}
              </p>
              <p>{g.approved ? "Disetujui" : "Menunggu persetujuan"}</p>
              <div className="flex flex-wrap gap-2">
                {g.can_review && !g.approved && button("approve", "Setujui")}
                {g.mine && g.approved && button("read", "Buka ringkasan")}
                {button("revoke", "Cabut")}
              </div>
              {action.variables?.suffix === "/" + g.id + "/read" &&
                action.data?.site_name && (
                  <p role="status">
                    {action.data.site_name} · Hadir {action.data.present_today}{" "}
                    dari {action.data.personnel_count}
                  </p>
                )}
            </article>
          );
        })
      )}
      {action.isError && <p role="alert">{action.error.message}</p>}
      {action.isSuccess && data.options.tips && (
        <p role="status">Permintaan berhasil diproses.</p>
      )}
    </section>
  );
}
