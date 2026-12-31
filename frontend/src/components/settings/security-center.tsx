"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";
import { ROLE_LABELS } from "@/lib/auth/permissions";

type SecurityEvent = { id: string; at: string; related: string; warning: boolean; label: string };
type Review = {
  organization_id: string; can_review: boolean; roles: string[]; method: string;
  active_devices: number; pending_notices: number; recovery_available: boolean; events: SecurityEvent[];
};

export function SecurityReview({ actor, close }: { actor: string; close: () => void }) {
  const [organization, setOrganization] = useState(false);
  const [related, setRelated] = useState<string>();
  const review = useQuery({
    queryKey: ["security-center", actor, organization],
    queryFn: () => api.get<Review>("auth/web/security-center", { params: { organization } }),
    retry: false, gcTime: 0, refetchOnWindowFocus: "always",
  });
  function changeScope() {
    setRelated(undefined);
    setOrganization(!organization);
  }
  if (review.isError) return <div role="alert">
    Riwayat keamanan tidak tersedia. Periksa hak akses atau masuk kembali.
    {organization && <Button variant="outline" onClick={changeScope}>Kembali ke akun saya</Button>}
  </div>;
  if (!review.data) return <p role="status">Memuat keamanan akun…</p>;
  const data = review.data;
  const events = data.events.filter(event => !related || event.related === related);
  return <div className="space-y-4 text-sm">
    <section className="space-y-1 rounded-lg border border-line p-3">
      <h3 className="font-semibold">Keamanan akun saya</h3>
      <p>Organisasi {data.organization_id.slice(0, 8)} · {data.roles.map(role => ROLE_LABELS[role] ?? role).join(", ")}</p>
      <p>Faktor kedua · {data.method === "webauthn" ? "Passkey" : "Authenticator"}</p>
      <p>{data.active_devices} perangkat pribadi aktif · {data.pending_notices} pemberitahuan tertunda</p>
      <p>{data.recovery_available
        ? "Jika kehilangan akses, pilih Gunakan kode pemulihan saat login. Pemulihan mengakhiri semua sesi web."
        : "Kode pemulihan tidak tersedia. Hubungi administrator lain untuk verifikasi identitas."}</p>
      {data.can_review && <Link href="/settings" onClick={close} className="block font-medium text-primary underline">
        Kelola perangkat, hak akses dan pemulihan akun
      </Link>}
    </section>
    <section className="space-y-2">
      <h3 className="font-semibold">{organization ? "Kejadian organisasi" : "Kejadian akun saya"}</h3>
      <p>Maksimal 30 kejadian terbaru dalam 30 hari terakhir.</p>
      {data.can_review && <Button size="sm" variant="outline" onClick={changeScope}>
        {organization ? "Kembali ke akun saya" : "Tinjau organisasi"}
      </Button>}
      {related && <Button size="sm" variant="ghost" onClick={() => setRelated(undefined)}>Semua kejadian</Button>}
      {!events.length && <p>Belum ada kejadian.</p>}
      <ol className="divide-y">
        {events.map(event => <li key={event.id} className="space-y-1 py-2">
          <p>{event.warning && <strong className="text-amber-800">Peringatan · </strong>}{event.label}</p>
          <time dateTime={event.at}>{new Date(event.at).toLocaleString("id-ID")}</time>
          <p className="break-all text-xs text-muted-foreground">Referensi audit {event.id}</p>
          {!related && events.some(other => other.id !== event.id && other.related === event.related) &&
            <Button size="sm" variant="outline" onClick={() => setRelated(event.related)}>Tindakan terkait</Button>}
        </li>)}
      </ol>
    </section>
  </div>;
}
