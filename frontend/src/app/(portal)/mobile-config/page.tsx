"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { canAccessNavHref } from "@/lib/auth/permissions";
import { MobileSettings } from "@/components/settings/mobile-settings";
import { MobileHealth } from "@/components/settings/mobile-health";
import { DeviceManagement } from "@/components/settings/device-management";
import { CriticalReviews } from "@/components/settings/critical-reviews";

export default function MobilePage() {
  const { session } = useSession();
  const permissions = session?.permissions;
  const actor = permissions?.user_id;
  const [selected, select] = useState("");
  const allowed = !!actor && canAccessNavHref("/mobile-config", permissions);
  const scopes = useQuery({
    queryKey: ["mobile-scopes", actor, permissions?.organization_id], enabled: allowed, gcTime: 0,
    queryFn: () => api.get<Record<string,string>>("/admin/mobile-config/scopes"),
  });
  if (!allowed) return <p>Akses administrator diperlukan.</p>;
  if (scopes.isError) return <p role="alert">Lingkup tidak dapat dimuat.</p>;
  if (!scopes.data) return <p>Memuat lingkup…</p>;
  const scope = scopes.data[selected] ? selected : Object.keys(scopes.data)[0];
  if (!scope) return <p>Tidak ada lingkup yang dapat dikelola.</p>;
  return <main className="space-y-6">
    <h1 className="text-2xl font-semibold">Aplikasi Mobile</h1>
    <MobileHealth key={actor} actor={actor} scopes={scopes.data} />
    <div className="rounded-xl border p-4 text-sm">
      <div className="flex gap-4 underline">
        <Link href="/support">Laporan masalah</Link>
        <Link href="/attendance-policies">Kebijakan absensi</Link>
        {canAccessNavHref("/system-health", permissions) && <Link href="/system-health">Kesehatan sistem</Link>}
      </div>
    </div>
    <label className="block">Lingkup pengaturan
      <select className="mt-2 block w-full rounded-md border bg-background p-2" value={scope} onChange={e => select(e.target.value)}>
        {Object.entries(scopes.data).map(([id,name]) => <option key={id} value={id}>{name}</option>)}
      </select>
    </label>
    <MobileSettings key={actor + scope} actor={actor} scope={scope} />
    <CriticalReviews key={actor} actor={actor} />
    <DeviceManagement key={"devices"+actor} actor={actor} />
  </main>;
}
