"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OfficePicker, OrganizationPicker } from "@/components/shared/entity-pickers";
import { Pagination } from "@/components/shared/pagination";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { DEFAULT_TIMEZONE, timestampIn, zoneLabel } from "@/lib/timezone";
import type { Paginated, UserItem } from "@/lib/api/types";

const roles: Record<string, string> = {
  employee: "Karyawan", supervisor: "Supervisor", squad_leader: "Danru", korlap: "Korlap",
  hr_admin: "HR", office_admin: "Admin lokasi", bujp_admin: "Admin BUJP",
  auditor: "Auditor", client_viewer: "Klien", super_admin: "Super admin",
};
const requiredSite = new Set(["squad_leader", "korlap"]);
const organizationOnly = new Set(["employee", "hr_admin", "super_admin"]);
type Grant = UserItem["roles"][number];
type History = {
  id: string; action: string; created_at: string; actor: string | null; reason: string | null;
  before: Grant[]; after: Grant[];
};
const historyLabels: Record<string, string> = {
  "employee.site_access_removed": "Akses lokasi dicabut", "employee.access_cleared": "Akses masa kerja dicabut",
  "account.created": "Akun dibuat", "admin.user_created": "Akun dibuat",
  "account.role_added": "Peran ditambahkan", "account.role_removed": "Peran dicabut",
};
const formatter = timestampIn(DEFAULT_TIMEZONE);

export function grantLabel(grant: Grant) {
  const scope = grant.office_name ?? (grant.office_id ? "Lokasi tercatat"
    : grant.name === "employee" ? "Akses pribadi"
    : grant.name === "supervisor" ? "Tim atasan langsung"
    : grant.organization_name ?? (grant.organization_id ? "Organisasi" : "Cakupan belum tercatat"));
  return `${roles[grant.name] ?? grant.name} · ${scope}`;
}

export function AccountRoleDialog({ account, canEdit, superAdmin, multiOrg, onClose }: {
  account: UserItem; canEdit: boolean; superAdmin: boolean; multiOrg: boolean; onClose: () => void;
}) {
  const client = useQueryClient();
  const [grants, setGrants] = useState(account.roles);
  const [saved, setSaved] = useState(account.roles);
  const [reason, setReason] = useState("");
  const [page, setPage] = useState(1);
  const history = useQuery({
    queryKey: ["account-role-history", account.id, page],
    queryFn: () => api.get<Paginated<History>>(endpoints.admin.userRoleHistory(account.id), { params: { page, page_size: 10 } }),
  });
  const save = useMutation({
    mutationFn: () => api.patch<UserItem>(endpoints.admin.userRoles(account.id), {
      roles: grants.map(({ name, organization_id, office_id }) => ({ name, organization_id, office_id })),
      expected_grant_ids: saved.flatMap((grant) => grant.id ? [grant.id] : []),
      reason: reason.trim() || undefined,
    }),
    onSuccess: async (updated) => {
      setGrants(updated.roles); setSaved(updated.roles); setReason(""); setPage(1);
      await Promise.all([client.invalidateQueries({ queryKey: ["admin-users"] }),
        client.invalidateQueries({ queryKey: ["account-role-history", account.id] })]);
    },
  });
  const dirty = JSON.stringify(grants) !== JSON.stringify(saved);
  function patch(index: number, fields: Partial<Grant>) {
    setGrants(grants.map((grant, i) => i === index ? { ...grant, ...fields } : grant));
    save.reset();
  }
  return <Dialog open onOpenChange={(open) => { if (!open && !save.isPending) onClose(); }}>
    <DialogContent className="max-h-[90dvh] max-w-3xl overflow-y-auto">
      <DialogHeader><DialogTitle>Kelola peran · {account.full_name}</DialogTitle>
        <DialogDescription>{account.email} · Lokasi kerja {account.work_office_names?.join(", ") || "belum tercatat"}</DialogDescription>
      </DialogHeader>
      <p className="text-sm text-muted-foreground">Karyawan memiliki akses pribadi. Cakupan tim Supervisor mengikuti Atasan Langsung. Danru dan Korlap memerlukan lokasi pemberian peran.</p>
      {grants.map((grant, i) => <div key={grant.id ?? i} className="grid gap-2 rounded border p-3">
        <strong className="text-sm">{grantLabel(grant)}</strong>
        {canEdit && <div className="flex flex-wrap gap-2">
          <Select className="w-48" aria-label={`Peran ${i + 1}`} value={grant.name} disabled={save.isPending}
            onChange={(event) => patch(i, { name: event.target.value, office_id: null, office_name: null })}>
            {Object.entries(roles).filter(([id]) => id !== "super_admin" || superAdmin)
              .map(([id, label]) => <option key={id} value={id}>{label}</option>)}
          </Select>
          {multiOrg && <OrganizationPicker ariaLabel={`Organisasi peran ${i + 1}`} disabled={save.isPending}
            value={grant.organization_id ?? account.organization_id} onChange={(value) => patch(i, {
              organization_id: value || account.organization_id, organization_name: null, office_id: null, office_name: null,
            })} />}
          {!organizationOnly.has(grant.name) && <OfficePicker ariaLabel={`Lokasi peran ${i + 1}`}
            placeholder={requiredSite.has(grant.name) ? "Pilih lokasi wajib" : "Lokasi opsional"}
            params={{ organization_id: grant.organization_id ?? account.organization_id, status: "active" }}
            disabled={save.isPending} value={grant.office_id ?? ""} onChange={(value) => patch(i, { office_id: value || null, office_name: null })} />}
          <Button variant="ghost" disabled={save.isPending || grants.length < 2}
            onClick={() => { save.reset(); setGrants(grants.filter((_, index) => index !== i)); }}>Cabut</Button>
        </div>}
      </div>)}
      {canEdit && <>
        <Button variant="outline" className="justify-self-start" disabled={save.isPending || grants.length >= 50}
          onClick={() => { save.reset(); setGrants([...grants, { name: "employee", organization_id: account.organization_id }]); }}>Tambah peran</Button>
        {dirty && <div className="space-y-1 rounded-md border p-3 text-sm" aria-live="polite">
          <p>Sebelum · {saved.map(grantLabel).join(", ") || "Tanpa peran"}</p>
          <p>Sesudah · {grants.map(grantLabel).join(", ") || "Tanpa peran"}</p>
          {grants.some(g => g.name === "auditor") && grants.some(g => ["hr_admin","office_admin","super_admin","bujp_admin"].includes(g.name)) &&
            <p role="alert">Periksa konflik antara tugas audit dan administrasi.</p>}
          <p>Setelah disimpan, sesi lama berakhir dan pengguna perlu masuk kembali.</p>
        </div>}
        <label className="grid gap-1 text-sm">Alasan perubahan (opsional)
          <Textarea maxLength={500} value={reason} disabled={save.isPending} onChange={(event) => setReason(event.target.value)} />
        </label>
        {save.error && <p role="alert" className="text-sm text-destructive">{save.error.message}</p>}
        {save.isSuccess && <p role="status" className="text-sm">Perubahan peran tersimpan.</p>}
        <Button className="justify-self-start" disabled={!dirty || save.isPending || !grants.length ||
          grants.some((grant) => requiredSite.has(grant.name) && !grant.office_id && !saved.some((old) =>
            old.id === grant.id && old.name === grant.name && old.office_id === grant.office_id))}
          onClick={() => save.mutate()}>Simpan peran</Button>
      </>}
      <section className="space-y-2 border-t pt-3 text-sm">
        <h3 className="font-semibold">Riwayat perubahan akses</h3>
        {history.isPending && <p>Memuat riwayat…</p>}
        {history.error && <p role="alert">{history.error.message}</p>}
        {history.data?.items.length === 0 && <p>Belum ada riwayat perubahan tercatat.</p>}
        {history.data?.items.map((entry) => <details key={entry.id} className="rounded border p-2">
          <summary className="cursor-pointer">{historyLabels[entry.action] ?? "Peran diubah"} · {entry.actor ?? "Pelaku tidak tercatat"} · {formatter.format(new Date(entry.created_at))} {zoneLabel(DEFAULT_TIMEZONE)}</summary>
          <p className="mt-2">Sebelum · {entry.before.map(grantLabel).join("; ") || "—"}</p>
          <p>Sesudah · {entry.after.map(grantLabel).join("; ") || "—"}</p>
          {entry.reason && <p>Alasan · {entry.reason}</p>}
        </details>)}
        <Pagination result={history.data} page={page} onPageChange={setPage} />
      </section>
    </DialogContent>
  </Dialog>;
}
