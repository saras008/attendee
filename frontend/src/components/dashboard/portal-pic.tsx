"use client";
import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

const profiles: Record<string, string> = {
  main: "PIC Utama",
  operations: "PIC Operasional",
  site: "PIC Lokasi",
  finance: "PIC Finance",
  auditor: "PIC Auditor",
  viewer: "Viewer",
};
const actions: Record<string, string> = {
  create: "Pengguna baru",
  change: "Ubah profil atau lokasi",
  delegate: "Pelimpahan sementara",
  replace: "Ganti pengguna",
  revoke: "Cabut akses",
};
const statuses: Record<string, string> = {
  pending: "Menunggu verifikasi",
  approved: "Disetujui",
  rejected: "Ditolak",
  revoked: "Dicabut",
  completed: "Selesai",
};
type Grant = {
  id: string;
  contract_id: string;
  profile: string;
  operation: string;
  full_name: string;
  email: string;
  status: string;
  starts: string;
  ends: string | null;
  reason: string;
  decision: string | null;
};
type Site = { id: string; label: string; today: string; active: boolean };
type Data = {
  destinations: { id: string; label: string; sources: string[] }[];
  contracts: Site[];
  requests: Grant[];
  admin: boolean;
};
const path = "/client-portal/pic";
const selectClass = "block w-full rounded border bg-background p-2";
export function PortalPic({
  office,
  scope,
  delegate = false,
}: {
  office?: string;
  scope: string;
  delegate?: boolean;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button
        type="button"
        size="sm"
        variant="outline"
        onClick={() => setOpen(true)}
      >
        Akses PIC
      </Button>
      <DialogContent className="max-h-[85vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            Akses PIC · {office ? scope : "Portal klien"}
          </DialogTitle>
          <DialogDescription>
            Setiap akun memiliki satu kontrak aktif. Admin penyedia
            memverifikasi permintaan. Profil tidak membuka data keuangan atau
            persetujuan Driver.
          </DialogDescription>
        </DialogHeader>
        {open && <Panel office={office} scope={scope} delegate={delegate} />}
      </DialogContent>
    </Dialog>
  );
}
function Panel({
  office,
  scope,
  delegate,
}: {
  office?: string;
  scope: string;
  delegate: boolean;
}) {
  const query = useQuery({
    queryKey: ["portal-pic", scope, office],
    queryFn: ({ signal }) =>
      api.get<Data>(path, { signal, params: { office_id: office } }),
    gcTime: 0,
    retry: false,
  });
  const [contract, setContract] = useState("");
  const [operation, setOperation] = useState("create");
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const data = query.data;
  if (query.isError)
    return (
      <p role="alert">
        Akses tidak tersedia. Periksa kembali izin dan kontrak.
      </p>
    );
  if (!data) return <p>Memuat akses…</p>;
  if (!data.contracts.length)
    return <p>Belum ada kontrak yang dapat dikelola.</p>;
  const selected =
    data.contracts.find((c) => c.id === contract) ?? data.contracts[0];
  const rows = data.requests.filter((r) => r.contract_id === selected.id);
  const needsTarget = ["change", "replace", "revoke"].includes(operation);
  const chosen = data.requests.find((r) => r.id === target);
  const same = operation === "change" || operation === "revoke";
  async function send(e: FormEvent<HTMLFormElement>, row?: Grant) {
    e.preventDefault();
    const form = e.currentTarget;
    const fields = Object.fromEntries(new FormData(form));
    const decision = (e.nativeEvent as SubmitEvent).submitter?.getAttribute(
      "value",
    );
    const payload = row
      ? {
          reason: fields.reason,
          action: decision,
          ...(decision === "approve" && fields.destination
            ? { destination: fields.destination }
            : {}),
          ...(decision === "approve" && fields.password
            ? { password: fields.password }
            : {}),
        }
      : {
          ...fields,
          contract_id: selected.id,
          operation,
          target_id: needsTarget ? target : null,
          ends: fields.ends || null,
        };
    setBusy(true);
    setMessage("");
    try {
      await api.post(row ? path + "/" + row.id : path, payload);
      form.reset();
      setTarget("");
      setOperation("create");
      setMessage(
        row ? "Keputusan dicatat." : "Permintaan menunggu verifikasi admin.",
      );
      await query.refetch();
    } catch {
      setMessage(
        "Tidak dapat menyimpan. Periksa periode, profil, identitas dan kewenangan.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-4 text-sm">
      <label>
        Kontrak tujuan
        <select
          className={selectClass}
          value={selected.id}
          onChange={(e) => {
            setContract(e.target.value);
            setTarget("");
            setMessage("");
          }}
        >
          {data.contracts.map((c) => (
            <option key={c.id} value={c.id}>
              {c.label}
              {!c.active ? " · Tidak aktif" : ""}
            </option>
          ))}
        </select>
      </label>
      {message && <p role="status">{message}</p>}
      {selected.active && (
        <form
          className="grid gap-3 sm:grid-cols-2"
          key={selected.id}
          onSubmit={(e) => send(e)}
        >
          <label>
            Permintaan
            <select
              className={selectClass}
              value={operation}
              onChange={(e) => {
                setOperation(e.target.value);
                setTarget("");
              }}
            >
              {Object.entries(actions)
                .filter(([v]) => v !== "delegate" || (!data.admin && !delegate))
                .map(([v, label]) => (
                  <option value={v} key={v}>
                    {label}
                  </option>
                ))}
            </select>
          </label>
          {needsTarget && (
            <label>
              Pengguna saat ini
              <select
                className={selectClass}
                required
                value={target}
                onChange={(e) => setTarget(e.target.value)}
              >
                <option value="">Pilih pengguna</option>
                {data.requests
                  .filter(
                    (g) =>
                      g.status === "approved" &&
                      (!delegate || g.profile !== "main"),
                  )
                  .map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.full_name} · {g.email}
                    </option>
                  ))}
              </select>
            </label>
          )}
          <label>
            Profil
            <select
              className={selectClass}
              name="profile"
              key={operation + target}
              defaultValue={
                operation === "delegate"
                  ? "main"
                  : (chosen?.profile ?? "viewer")
              }
            >
              {Object.entries(profiles)
                .filter(([v]) =>
                  operation === "delegate"
                    ? v === "main"
                    : !delegate || v !== "main",
                )
                .map(([v, label]) => (
                  <option value={v} key={v}>
                    {label}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Nama lengkap
            <Input
              name="full_name"
              key={operation + target}
              required
              readOnly={same}
              defaultValue={same ? chosen?.full_name : ""}
            />
          </label>
          <label>
            Email
            <Input
              name="email"
              type="email"
              key={operation + target}
              required
              readOnly={same}
              defaultValue={same ? chosen?.email : ""}
            />
          </label>
          <label>
            Mulai
            <Input
              name="starts"
              type="date"
              defaultValue={selected.today}
              readOnly={operation !== "delegate"}
              required
            />
          </label>
          <label>
            Akhir akses
            <Input
              name="ends"
              type="date"
              required={operation === "delegate"}
            />
          </label>
          <label>
            Alasan {operation === "change" ? "dan lokasi yang diminta" : ""}
            <Input name="reason" minLength={3} maxLength={250} required />
          </label>
          <Button type="submit" disabled={busy}>
            Ajukan permintaan
          </Button>
        </form>
      )}
      <h3 className="font-semibold">Riwayat dan peninjauan</h3>
      {!rows.length && <p>Belum ada permintaan pada kontrak ini.</p>}
      {rows.map((r) => (
        <article className="space-y-2 rounded border p-3" key={r.id}>
          <strong>
            {r.full_name} · {profiles[r.profile]}
          </strong>
          <p>
            {r.email} · {actions[r.operation]} · {statuses[r.status]}
          </p>
          <p>
            {r.starts} – {r.ends ?? "Mengikuti kontrak"} · {r.reason}
          </p>
          {r.decision && <p>Keputusan admin · {r.decision}</p>}
          {data.admin && ["approved", "pending"].includes(r.status) && (
            <form className="space-y-2" onSubmit={(e) => send(e, r)}>
              {r.status === "pending" && r.operation === "change" && (
                <label>
                  Lokasi dan layanan setelah verifikasi
                  <select name="destination" className={selectClass}>
                    <option value="">Tetap pada kontrak saat ini</option>
                    {data.destinations
                      .filter((d) => d.sources.includes(r.contract_id))
                      .map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.label}
                        </option>
                      ))}
                  </select>
                </label>
              )}
              <label>
                Catatan keputusan
                <Input name="reason" required minLength={3} maxLength={250} />
              </label>
              {r.status === "pending" &&
                ["create", "replace", "delegate"].includes(r.operation) && (
                  <label>
                    Sandi awal untuk persetujuan · minimal 12 karakter, huruf
                    besar, kecil, angka dan simbol
                    <Input
                      name="password"
                      type="password"
                      autoComplete="new-password"
                    />
                  </label>
                )}
              {r.status === "pending" ? (
                <>
                  <Button disabled={busy} value="approve">
                    Setujui
                  </Button>{" "}
                  <Button disabled={busy} variant="outline" value="reject">
                    Tolak
                  </Button>
                </>
              ) : (
                <Button disabled={busy} variant="destructive" value="revoke">
                  Cabut segera
                </Button>
              )}
            </form>
          )}
        </article>
      ))}
    </div>
  );
}
