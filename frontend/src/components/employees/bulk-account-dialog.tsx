"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { OfficePicker } from "@/components/shared/entity-pickers";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Alert } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Employee, EmployeeOffice, Paginated } from "@/lib/api/types";

type Role = "employee" | "supervisor" | "squad_leader" | "korlap";
type Draft = { employee: Employee; email: string; role: Role; office: string };
type Result = {
  employee_id: string;
  email?: string;
  status: "ready" | "created" | "skipped" | "failed";
  reason?: string;
  initial_password?: string;
};

const LIMIT = 25;
const roles: Record<Role, string> = {
  employee: "Karyawan",
  supervisor: "Karyawan + Supervisor",
  squad_leader: "Karyawan + Danru",
  korlap: "Karyawan + Korlap",
};
const statuses: Record<Result["status"], string> = {
  ready: "Siap dibuat", created: "Berhasil dibuat", skipped: "Dilewati", failed: "Perlu diperbaiki",
};

function OfficeChoice({ draft, disabled, scopeKey, onChange }: {
  draft: Draft; disabled: boolean; scopeKey: string; onChange: (office: string) => void;
}) {
  const offices = useQuery({
    queryKey: ["bulk-account-offices", scopeKey, draft.employee.id],
    queryFn: () => api.get<EmployeeOffice[]>(endpoints.employees.offices(draft.employee.id)),
  });
  return (
    <div>
      <Select aria-label={`Lokasi ${draft.employee.full_name}`} disabled={disabled || !offices.data?.length}
        value={draft.office} onChange={(event) => onChange(event.target.value)}>
        <option value="">{offices.isPending ? "Memuat lokasi…" : "Pilih lokasi penugasan"}</option>
        {offices.data?.map((office) => <option key={office.office_id} value={office.office_id}>{office.office_name ?? office.office_code}</option>)}
      </Select>
      {offices.isError && <Button type="button" variant="link" onClick={() => void offices.refetch()}>Muat ulang lokasi</Button>}
      {offices.data?.length === 0 && <p className="text-xs text-muted-foreground">Tetapkan lokasi pada profil karyawan dahulu.</p>}
    </div>
  );
}

export function BulkAccountDialog({ organizations, initialOrganization, initialSearch = "", initialService = "", scopeKey, onClose, onCreated }: {
  organizations: { id: string; name: string }[];
  initialOrganization: string;
  initialSearch?: string;
  initialService?: string;
  scopeKey: string;
  onClose: () => void;
  onCreated: () => void;
}) {
  const [organization, setOrganization] = useState(initialOrganization);
  const [search, setSearch] = useState(initialSearch);
  const term = useDebouncedValue(search);
  const [page, setPage] = useState(1);
  const [site, setSite] = useState("");
  const [service, setService] = useState(initialService);
  const [issued, setIssued] = useState<Result[]>([]);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [results, setResults] = useState<Result[]>([]);
  const [committed, setCommitted] = useState(false);
  const [error, setError] = useState("");
  const candidates = useQuery({
    queryKey: ["employees", "bulk-account-candidates", scopeKey, organization, term, page, site, service],
    enabled: Boolean(organization) && !committed,
    queryFn: () => api.get<Paginated<Employee>>(endpoints.employees.list, {
      params: { organization_id: organization, has_account: false, status: "active", bulk_candidate: true, office_id: site || undefined, service_line: service || undefined, search: term || undefined, page, page_size: 10 },
    }),
  });
  const request = useMutation({
    gcTime: 0,
    mutationFn: (commit: boolean) => {
      const ready = new Set(results.filter((item) => item.status === "ready").map((item) => item.employee_id));
      return api.post<Result[]>(endpoints.employees.bulkAccounts, {
        organization_id: organization,
        dry_run: !commit,
        employees: drafts.filter((draft) => !commit || ready.has(draft.employee.id)).map((draft) => ({
          employee_id: draft.employee.id, email: draft.email.trim() || undefined, role: draft.role, office_id: draft.office || undefined,
        })),
      });
    },
    onError: (failure) => { setResults([]); setError(failure.message); },
    onSuccess: (rows, commit) => {
      if (!commit) {
        setResults(rows);
        return;
      }
      setCommitted(true);
      setResults((previous) => [...previous.filter((row) => row.status !== "ready"), ...rows]);
      const created = rows.filter((item) => item.status === "created");
      if (created.length) {
        setIssued((previous) => [...previous, ...created]);
        onCreated();
      }
    },
  });

  const readyCount = results.filter((item) => item.status === "ready").length;
  const createdCount = issued.length;
  const failed = new Set(results.filter((item) => item.status === "failed").map((item) => item.employee_id));
  const credentialsAvailable = createdCount > 0;
  const selectable = (candidates.data?.items ?? []).filter((employee) =>
    !drafts.some((draft) => draft.employee.id === employee.id));
  const resultsByEmployee = new Map(results.map((item) => [item.employee_id, item]));
  function updateDrafts(next: Draft[]) {
    setDrafts(next);
    setResults([]);
    setError("");
  }
  function patch(id: string, changes: Partial<Draft>) {
    updateDrafts(drafts.map((draft) => draft.employee.id === id ? { ...draft, ...changes } : draft));
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !request.isPending && !credentialsAvailable) onClose(); }}>
      <DialogContent className="max-h-[90dvh] max-w-4xl overflow-y-auto">
        <DialogTitle>Buat akun massal</DialogTitle>
        <DialogDescription>Pilih hingga {LIMIT} karyawan yang belum punya akun. Tinjau email dan hak akses sebelum akun dibuat.</DialogDescription>
        {!committed && <>
          <label className="space-y-1 text-sm font-medium">
            <span>Organisasi tujuan</span>
            <Select value={organization} disabled={request.isPending || credentialsAvailable} onChange={(event) => {
              setOrganization(event.target.value); setPage(1); setSearch(""); setSite(""); setService(""); updateDrafts([]);
            }}>
              <option value="">Pilih organisasi</option>
              {organizations.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </label>
          <Input aria-label="Cari karyawan tanpa akun" placeholder="Cari nama atau nomor karyawan" value={search}
            disabled={!organization || request.isPending} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
          {!organization && <p className="text-sm text-muted-foreground">Pilih organisasi untuk melihat kandidat.</p>}
          {!!organization && <div className="grid gap-2 sm:grid-cols-2">
            <OfficePicker ariaLabel="Lokasi kerja kandidat" placeholder="Semua lokasi kerja" value={site}
              params={{ organization_id: organization }} disabled={request.isPending}
              onChange={(value) => { setSite(value); setPage(1); }} />
            <Select aria-label="Lini layanan kandidat" value={service} disabled={request.isPending} onChange={(event) => { setService(event.target.value); setPage(1); }}>
              <option value="">Semua lini layanan</option><option value="security">Security</option>
              <option value="cleaning">Cleaning</option><option value="manpower">Manpower</option>
            </Select>
          </div>}
          {candidates.isError && <Alert variant="destructive">Daftar karyawan gagal dimuat. <Button variant="link" onClick={() => void candidates.refetch()}>Coba lagi</Button></Alert>}
          {candidates.isFetching && <p className="text-sm text-muted-foreground" role="status">Memuat karyawan…</p>}
          {!candidates.isFetching && candidates.data && <p className="text-sm text-muted-foreground">
            {candidates.data.total > 0 ? `${candidates.data.total} kandidat aktif tanpa akun`
              : search || site || service ? "Tidak ada kandidat yang cocok dengan pencarian dan filter."
                : "Organisasi ini belum memiliki kandidat aktif tanpa akun."}
          </p>}
          {!candidates.isFetching && candidates.data?.total === 0 && (search || site || service) &&
            <Button variant="link" onClick={() => { setSearch(""); setSite(""); setService(""); setPage(1); }}>Hapus pencarian dan filter</Button>}
          {selectable.length > 0 && (
            <Button variant="outline" size="sm" disabled={request.isPending || drafts.length >= LIMIT} onClick={() => {
              updateDrafts([...drafts, ...selectable.slice(0, LIMIT - drafts.length).map((employee): Draft => ({
                employee, email: employee.email ?? "", role: "employee", office: "",
              }))]);
            }}>Pilih karyawan di halaman ini</Button>
          )}
          {!!candidates.data?.items.length && <div className="max-h-40 space-y-1 overflow-auto rounded border p-2">
            {candidates.data.items.map((employee) => {
              const chosen = drafts.some((draft) => draft.employee.id === employee.id);
              return <label key={employee.id} className="flex items-center gap-2 py-1 text-sm">
                <input type="checkbox" checked={chosen} disabled={request.isPending || (!chosen && drafts.length >= LIMIT)}
                  onChange={() => updateDrafts(chosen ? drafts.filter((draft) => draft.employee.id !== employee.id) :
                    [...drafts, { employee, email: employee.email ?? "", role: "employee", office: "" }])} />
                {employee.full_name} · {employee.employee_number}
              </label>;
            })}
          </div>}
          {(candidates.data?.pages ?? 0) > 1 && <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={page === 1 || request.isPending} onClick={() => setPage(page - 1)}>Sebelumnya</Button>
            <Button variant="outline" size="sm" disabled={page >= (candidates.data?.pages ?? 1) || request.isPending} onClick={() => setPage(page + 1)}>Berikutnya</Button>
          </div>}
          <p className="text-sm text-muted-foreground">Terpilih {drafts.length} dari {LIMIT}. Supervisor meninjau cuti anggota yang menetapkannya sebagai Atasan Langsung. Danru dan Korlap memerlukan lokasi penugasan.</p>
        </>}
        {error && <Alert variant="destructive">{error}</Alert>}
        {committed && <Alert>
          {createdCount} akun berhasil dibuat. Kata sandi awal hanya ditampilkan pada hasil ini. Sampaikan secara pribadi kepada pemilik akun.
        </Alert>}
        {drafts.length > 0 && <ul className="space-y-2">
          {drafts.map((draft) => {
            const row = resultsByEmployee.get(draft.employee.id);
            return <li key={draft.employee.id} className="space-y-2 rounded border p-3">
              <p className="text-sm font-semibold">{draft.employee.full_name} · {draft.employee.employee_number}</p>
              {!committed && <div className="grid gap-2 sm:grid-cols-3">
                <Button size="sm" variant="ghost" disabled={request.isPending} onClick={() =>
                  updateDrafts(drafts.filter((item) => item.employee.id !== draft.employee.id))}>Hapus pilihan</Button>
                <Input type="email" aria-label={`Email login ${draft.employee.full_name}`} placeholder="Email login"
                  value={draft.email} disabled={request.isPending} onChange={(event) => patch(draft.employee.id, { email: event.target.value })} />
                <Select aria-label={`Role ${draft.employee.full_name}`} value={draft.role} disabled={request.isPending}
                  onChange={(event) => patch(draft.employee.id, { role: event.target.value as Role, office: "" })}>
                  {Object.entries(roles).map(([role, name]) => <option key={role} value={role}>{name}</option>)}
                </Select>
                {(draft.role === "squad_leader" || draft.role === "korlap") && <OfficeChoice draft={draft}
                  disabled={request.isPending} scopeKey={scopeKey} onChange={(office) => patch(draft.employee.id, { office })} />}
              </div>}
              {row && <p className="text-sm" role="status">{statuses[row.status]}{row.reason ? ` · ${row.reason}` : ""}</p>}

            </li>;
          })}
        </ul>}
        {credentialsAvailable && <section className="space-y-2">
          <h3 className="text-sm font-semibold">Kata sandi awal akun berhasil</h3>
          {issued.map((row) => <div key={row.employee_id} className="flex flex-wrap items-center gap-2 text-sm">
            <span>{row.email}</span><code className="rounded border px-2 py-1">{row.initial_password}</code>
            <Button size="sm" variant="outline" onClick={async () => {
              try { await navigator.clipboard.writeText(row.initial_password ?? ""); }
              catch { setError("Tidak dapat menyalin otomatis. Salin kata sandi dari layar."); }
            }}>Salin kata sandi</Button>
          </div>)}
        </section>}
        {committed && failed.size > 0 && <Button variant="outline" className="justify-self-start" onClick={() => {
          updateDrafts(drafts.filter((draft) => failed.has(draft.employee.id)));
          setCommitted(false); request.reset();
        }}>Perbaiki dan coba ulang {failed.size} akun</Button>}
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="outline" disabled={request.isPending} onClick={onClose}>
            {credentialsAvailable ? "Selesai dan hapus dari layar" : "Tutup"}
          </Button>
          {!committed && <>
            <Button variant={readyCount ? "outline" : "default"} disabled={!drafts.length || request.isPending} onClick={() => {
              setError(""); request.mutate(false);
            }}>{request.isPending && request.variables === false ? "Memvalidasi…" : "Validasi akun"}</Button>
            {readyCount > 0 && <Button disabled={request.isPending} onClick={() => { setError(""); request.mutate(true); }}>
              {request.isPending ? "Membuat akun…" : `Buat ${readyCount} akun yang siap`}
            </Button>}
          </>}
        </div>
      </DialogContent>
    </Dialog>
  );
}
