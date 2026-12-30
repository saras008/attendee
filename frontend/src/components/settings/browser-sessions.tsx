"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { api } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";

type Browser = {
  id: string; label: string | null; current: boolean; last_login: string; trusted_until: string | null;
  sessions: { id: string; current: boolean; expires_at: string }[];
};
const time = (value: string) => new Date(value).toLocaleString("id-ID", {dateStyle: "medium", timeStyle: "short"});

export function BrowserSessions({ actor, close, logout }: { actor: string; close: () => void; logout: () => void }) {
  const [label, setLabel] = useState("");
  const cache = useQueryClient();
  const browsers = useQuery({
    queryKey: ["web-sessions", actor], retry: false,
    queryFn: () => api.get<Browser[]>("auth/web/sessions"),
  });
  const action = useMutation({
    mutationFn: async ({ path }: { path: string; current?: boolean }) => {
      if (path === "trust") {
        await stepUp();
        await api.post("auth/web/trust", { label: label.trim() });
      } else {
        await api.delete("auth/web/" + path);
      }
    },
    onSuccess: async (_, variables) => {
      if (variables.current) { close(); logout(); return; }
      setLabel("");
      await cache.invalidateQueries({ queryKey: ["device-management"] });
      await browsers.refetch();
    },
  });
  return <Dialog open onOpenChange={value => { if (!value) close(); }}>
    <DialogContent className="max-h-[85vh] overflow-auto">
      <DialogHeader>
        <DialogTitle>Peramban dan sesi</DialogTitle>
        <DialogDescription>Peramban tepercaya tetap memerlukan kunci akses saat masuk. Menghapus peramban mengakhiri semua sesinya.</DialogDescription>
      </DialogHeader>
      {browsers.isPending && <p role="status">Memuat sesi…</p>}
      {browsers.isError && <p role="alert">Masuk dengan kunci akses untuk mengelola sesi web.</p>}
      {browsers.data?.map(browser => <section className="space-y-2 border-t pt-3 text-sm" key={browser.id}>
        <strong>{browser.label || "Peramban"}{browser.current && " (saat ini)"}</strong>
        <p>Terakhir masuk {time(browser.last_login)}</p>
        {browser.trusted_until && <p>Dipercaya hingga {time(browser.trusted_until)}</p>}
        {browser.sessions.map(session => <div key={session.id} className="flex flex-wrap items-center justify-between gap-2">
          <span>{session.current ? "Sesi ini" : "Sesi lain"} · hingga {time(session.expires_at)}</span>
          <Button variant="outline" size="sm" disabled={action.isPending}
            onClick={() => action.mutate({ path: "sessions/" + session.id, current: session.current })}>Akhiri sesi</Button>
        </div>)}
        {browser.current && <div className="flex flex-wrap gap-2">
          <Input className="min-w-36 flex-1" placeholder="Nama peramban" aria-label="Nama peramban" maxLength={64}
            value={label} onChange={e => setLabel(e.target.value)} />
          <Button disabled={!label.trim() || action.isPending} onClick={() => action.mutate({ path: "trust" })}>Percayai 30 hari</Button>
        </div>}
        <Button variant="ghost" size="sm" disabled={action.isPending}
          onClick={() => action.mutate({ path: "browsers/" + browser.id, current: browser.current })}>Hapus peramban</Button>
      </section>)}
      {action.isError && <p role="alert">Tindakan gagal. Periksa kunci akses dan coba lagi.</p>}
    </DialogContent>
  </Dialog>;
}
