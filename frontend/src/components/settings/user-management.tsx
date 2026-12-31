"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Link2, Plus, Search, ShieldCheck, SlidersHorizontal, Smartphone, Trash2, UserCheck, UserX, Users, UsersRound } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import { UserMfaDialog } from "./user-mfa-dialog";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmployeePicker, OfficePicker, OrganizationPicker } from "@/components/shared/entity-pickers";
import { MetricCard, metricTones } from "@/components/shared/metric-card";
import { Pagination } from "@/components/shared/pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useToast } from "@/components/ui/toast";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Paginated, UserItem } from "@/lib/api/types";
import { BulkAccountDialog } from "@/components/employees/bulk-account-dialog";
import { DeviceManagement } from "./device-management";
import { AccountRoleDialog, grantLabel } from "./account-role-dialog";
import { cn, formatNumber } from "@/lib/utils";
import { DEFAULT_TIMEZONE, timestampIn, zoneLabel } from "@/lib/timezone";

const serviceOptions = { security: "Security", cleaning: "Cleaning", manpower: "Manpower" };
const deviceOptions = { true: "Terikat", false: "Belum terikat" };
const scopeOptions = { single_site: "Satu lokasi", multiple_sites: "Beberapa lokasi", organization: "Seluruh organisasi" };
const loginOptions = { unrecorded: "Belum ada login tercatat", 30: "Tidak login ≥ 30 hari", 60: "Tidak login ≥ 60 hari", 90: "Tidak login ≥ 90 hari" };
const emptyFilters = { service_line: "", device_bound: "", access_scope: "", office_id: "", work_office_id: "", last_login: "", organization_id: "" };
type FilterName = keyof typeof emptyFilters;
const loginFormatter = timestampIn(DEFAULT_TIMEZONE);

type RoleOption = { value: string; label: string; backendRole: string; needsOffice: boolean };

type BoundDevice = {
  verified?: boolean;
  status?: string;
  device_label: string | null;
  device_platform: string | null;
};

// Template roles map onto existing backend roles. Cleaning and Security supervisors share the
// backend "supervisor" role; the site they are placed at distinguishes them.
const ROLE_OPTIONS: RoleOption[] = [
  { value: "administrator", label: "Super Admin", backendRole: "super_admin", needsOffice: false },
  { value: "cleaning_supervisor", label: "Cleaning Supervisor", backendRole: "supervisor", needsOffice: true },
  { value: "security_supervisor", label: "Security Supervisor", backendRole: "supervisor", needsOffice: true },
  { value: "hr_payroll", label: "HR & Payroll", backendRole: "hr_admin", needsOffice: false },
  { value: "staff", label: "Staff", backendRole: "employee", needsOffice: false },
];

const ROLE_LABELS: Record<string, string> = {
  super_admin: "Super Admin",
  supervisor: "Supervisor",
  office_admin: "Office Admin",
  hr_admin: "HR & Payroll",
  employee: "Staff",
  squad_leader: "Komandan Regu",
  korlap: "Korlap",
};

const ADMIN_ROLES = new Set(["super_admin", "supervisor", "hr_admin", "office_admin"]);

type CreateForm = {
  full_name: string;
  email: string;
  password: string;
  organization_id: string;
  role: string;
  office_id: string;
  employee_id: string;
  is_active: boolean;
};

function defaultForm(orgId: string): CreateForm {
  return { full_name: "", email: "", password: "", organization_id: orgId, role: "staff", office_id: "", employee_id: "", is_active: true };
}

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]?.toUpperCase() ?? "").join("") || "?";
}

export function UserManagement() {
  const { session } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const isSuperAdmin = Boolean(session?.permissions.is_super_admin);
  const sessionOrgId = session?.permissions.organization_id ?? "";

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [filters, setFilters] = useState(emptyFilters);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const organizationCount = useQuery({
    queryKey: ["admin-users-organization-count"],
    queryFn: () => api.get<Paginated<unknown>>(endpoints.organizations.list, { params: { page: 1, page_size: 1 } }),
    enabled: isSuperAdmin && advancedOpen,
  });
  const canFilterOrg = (session?.permissions.organization_ids?.length ?? 0) > 1
    || (isSuperAdmin && (organizationCount.data?.total ?? 0) > 1);
  function changeFilter(name: FilterName, value: string) {
    setPage(1);
    setFilters((current) => ({ ...current, [name]: value, ...(name === "organization_id" ? { office_id: "", work_office_id: "" } : {}) }));
  }
  const organization = canFilterOrg ? filters.organization_id : "";
  const activeFilters = [
    ["service_line", "Lini layanan", serviceOptions[filters.service_line as keyof typeof serviceOptions]],
    ["device_bound", "Perangkat", deviceOptions[filters.device_bound as keyof typeof deviceOptions]],
    ["access_scope", "Cakupan peran", scopeOptions[filters.access_scope as keyof typeof scopeOptions]],
    ["work_office_id", "Lokasi kerja", filters.work_office_id ? "Lokasi dipilih" : ""],
    ["office_id", "Lokasi pemberian peran", filters.office_id ? "Lokasi dipilih" : ""],
    ["last_login", "Login terakhir", loginOptions[filters.last_login as keyof typeof loginOptions]],
    ["organization_id", "Organisasi", organization ? "Organisasi dipilih" : ""],
  ] as const;
  const [roleTarget, setRoleTarget] = useState<UserItem>();
  const [bulkOpen, setBulkOpen] = useState(false);
  const canBulk = !isSuperAdmin && Boolean(session?.permissions.roles.includes("hr_admin"));
  const bulkOrganizations = useQuery({
    queryKey: ["account-bulk-organizations", session?.permissions.user_id, sessionOrgId],
    queryFn: () => api.get<Paginated<{ id: string; name: string }>>(endpoints.organizations.list, {
      params: { page: 1, page_size: 100 },
    }),
    enabled: canBulk && bulkOpen,
  });
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState<CreateForm>(() => defaultForm(sessionOrgId));
  const [emailTarget, setEmailTarget] = useState<UserItem | null>(null);
  const [loginEmail, setLoginEmail] = useState("");
  const [globalConfirmed, setGlobalConfirmed] = useState(false);
  const [statusTarget, setStatusTarget] = useState<UserItem | null>(null);
  const [resetTarget, setResetTarget] = useState<UserItem | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [mfaTarget, setMfaTarget] = useState<UserItem | null>(null);
  const [deviceTarget, setDeviceTarget] = useState<UserItem | null>(null);
  const [deviceResetReason, setDeviceResetReason] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<UserItem | null>(null);
  const hasFilters = activeFilters.some(([, , value]) => Boolean(value)) || Boolean(search || roleFilter || statusFilter);
  function resetFilters() {
    setPage(1); setSearch(""); setRoleFilter(""); setStatusFilter(""); setFilters(emptyFilters);
  }
  function useAccessLocationAsWorkLocation() {
    setPage(1);
    setFilters((current) => ({ ...current, work_office_id: current.office_id, office_id: "" }));
  }
  const debouncedSearch = useDebouncedValue(search);

  const deviceUserId = deviceTarget?.id ?? "";
  const deviceQuery = useQuery({
    queryKey: ["admin-user-device", deviceUserId],
    queryFn: ({ signal }) => api.get<BoundDevice | null>(endpoints.admin.userDevice(deviceUserId), { signal }),
    enabled: Boolean(deviceTarget),
  });

  const resetDeviceMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      api.post(endpoints.admin.userResetDevice(id), { reason }),
    onSuccess: async (_, { id }) => {
      await queryClient.cancelQueries({ queryKey: ["admin-user-device", id] });
      queryClient.setQueryData(["admin-user-device", id], null);
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setDeviceTarget(null);
      setDeviceResetReason("");
      toast({ title: "Ikatan perangkat berhasil direset", description: "Pengguna dapat masuk dari ponsel baru.", variant: "success" });
    },
  });

  const usersQuery = useQuery({
    queryKey: ["admin-users", page, debouncedSearch, roleFilter, statusFilter, filters, organization],
    queryFn: () =>
      api.get<Paginated<UserItem>>(endpoints.admin.users, {
        params: {
          page,
          page_size: 20,
          search: debouncedSearch || undefined,
          role: roleFilter || undefined,
          is_active: statusFilter || undefined,
          service_line: filters.service_line || undefined,
          device_bound: filters.device_bound || undefined,
          access_scope: filters.access_scope || undefined,
          office_id: filters.office_id || undefined,
          work_office_id: filters.work_office_id || undefined,
          last_login: filters.last_login || undefined,
          organization_id: organization || undefined,
        },
      }),
  });

  const users = useMemo(() => usersQuery.data?.items ?? [], [usersQuery.data?.items]);
  const stats = useMemo(() => ({
    total: usersQuery.data?.total ?? users.length,
    active: users.filter((u) => u.is_active).length,
    admins: users.filter((u) => u.roles.some((r) => ADMIN_ROLES.has(r.name))).length,
    linked: users.filter((u) => u.employee_id).length,
  }), [users, usersQuery.data?.total]);

  const availableRoles = ROLE_OPTIONS.filter(option => isSuperAdmin || option.backendRole !== "super_admin");
  const selectedRole = availableRoles.find(option => option.value === form.role) ?? availableRoles[0];
  const creatingSuperAdmin = selectedRole.backendRole === "super_admin";

  const createMutation = useMutation({
    mutationFn: () => {
      const orgId = isSuperAdmin ? form.organization_id : sessionOrgId;
      if (!orgId) throw new Error("Perusahaan wajib dipilih");
      if (!creatingSuperAdmin && !form.employee_id) throw new Error("Karyawan wajib dipilih");
      if (selectedRole.needsOffice && !form.office_id) throw new Error("Site / cabang wajib dipilih untuk supervisor");
      return api.post<UserItem>(endpoints.admin.users, {
        email: form.email.trim(),
        full_name: form.full_name.trim(),
        password: form.password,
        organization_id: orgId,
        is_active: form.is_active,
        roles: [
          {
            name: selectedRole.backendRole,
            organization_id: creatingSuperAdmin ? undefined : orgId,
            office_id: selectedRole.needsOffice ? form.office_id : undefined,
          },
        ],
        employee_id: creatingSuperAdmin ? undefined : form.employee_id,
      });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setCreateOpen(false);
      setForm(defaultForm(sessionOrgId));
      toast({ title: "Akun pengguna dibuat", variant: "success" });
    },
    onError: (e) => toast({ title: "Gagal membuat pengguna", description: (e as Error).message, variant: "error" }),
  });

  const emailMutation = useMutation({
    mutationFn: (id: string) => api.patch<void>(endpoints.admin.userEmail(id), { email: loginEmail.trim() }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setEmailTarget(null);
      toast({ title: "Email login diperbarui", variant: "success" });
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) => api.patch<UserItem>(endpoints.admin.userStatus(id), { is_active }),
    onSuccess: async (_data, vars) => {
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setStatusTarget(null);
      toast({ title: vars.is_active ? "Akun diaktifkan" : "Akun dinonaktifkan", variant: "success" });
    },
    onError: (e) => toast({ title: "Gagal mengubah status", description: (e as Error).message, variant: "error" }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.delete(endpoints.admin.user(id)),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setDeleteTarget(null);
      toast({ title: "Akun pengguna dihapus", variant: "success" });
    },
    onError: (e) => toast({ title: "Gagal menghapus pengguna", description: (e as Error).message, variant: "error" }),
  });

  const resetPasswordMutation = useMutation({
    mutationFn: () => {
      if (!resetTarget) throw new Error("Pengguna belum dipilih");
      return api.post<UserItem>(endpoints.admin.userResetPassword(resetTarget.id), { new_password: newPassword });
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setResetTarget(null);
      setNewPassword("");
      toast({ title: "Password berhasil direset", variant: "success" });
    },
    onError: (e) => toast({ title: "Gagal mereset password", description: (e as Error).message, variant: "error" }),
  });

  const canSubmit = Boolean(form.full_name.trim() && form.email.trim() && form.password.length >= 12
    && (!creatingSuperAdmin || globalConfirmed));
  const canResetPassword = Boolean(
    newPassword.length >= 12
      && /[a-z]/.test(newPassword)
      && /[A-Z]/.test(newPassword)
      && /\d/.test(newPassword)
      && /[^A-Za-z0-9]/.test(newPassword),
  );

  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard stacked icon={Users} label="Total Pengguna" value={formatNumber(stats.total)} tone={metricTones.blue} />
        <MetricCard stacked icon={UserCheck} label="Pengguna Aktif" value={formatNumber(stats.active)} tone={metricTones.green} detail={`dari ${users.length} di halaman ini`} />
        <MetricCard stacked icon={ShieldCheck} label="Admin & Supervisor" value={formatNumber(stats.admins)} tone={metricTones.violet} />
        <MetricCard stacked icon={Link2} label="Terhubung Karyawan" value={formatNumber(stats.linked)} tone={metricTones.orange} />
      </div>

      {(isSuperAdmin || canBulk) && <DeviceManagement key={session?.permissions.user_id} actor={session?.permissions.user_id ?? ""} />}
      <Card className="border-slate-200 bg-white">
        <CardContent className="space-y-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-full sm:min-w-56 sm:flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                aria-label="Cari pengguna"
                placeholder="Cari nama, email, atau nomor karyawan…"
                className="bg-slate-50 pl-9"
                value={search}
                onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              />
            </div>
            <Select aria-label="Filter peran" value={roleFilter} onChange={(e) => { setRoleFilter(e.target.value); setPage(1); }} className="w-auto bg-slate-50 lg:w-48">
              <option value="">Semua Peran</option>
              <option value="super_admin">Super Admin</option>
              <option value="supervisor">Supervisor</option>
              <option value="hr_admin">HR & Payroll</option>
              <option value="employee">Staff</option>
              <option value="squad_leader">Komandan Regu</option>
              <option value="korlap">Korlap</option>
            </Select>
            <Select aria-label="Filter status" value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }} className="w-auto bg-slate-50 lg:w-40">
              <option value="">Semua Status</option>
              <option value="true">Aktif</option>
              <option value="false">Nonaktif</option>
            </Select>
            <OfficePicker ariaLabel="Lokasi kerja" placeholder="Semua lokasi kerja" className="w-full bg-slate-50 sm:w-52"
              value={filters.work_office_id} params={{ organization_id: organization || undefined }}
              onChange={(value) => changeFilter("work_office_id", value)} />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" aria-expanded={advancedOpen} aria-controls="account-advanced-filters"
              onClick={() => setAdvancedOpen(!advancedOpen)}><SlidersHorizontal className="size-4" aria-hidden="true" /> Filter lainnya</Button>
            {canBulk && <Button variant="outline" onClick={() => setBulkOpen(true)}><UsersRound className="size-4 text-blue-700" aria-hidden="true" /> Buat akun massal</Button>}
            <Button className="bg-blue-700 hover:bg-blue-800" onClick={() => { setForm(defaultForm(sessionOrgId)); setGlobalConfirmed(false); setCreateOpen(true); }}>
              <Plus className="size-4" /> Tambah Pengguna
            </Button>
            {!hasFilters && usersQuery.data && <Badge variant="default" className="gap-1.5 sm:ml-auto">
              <ShieldCheck className="size-3.5" aria-hidden="true" />{formatNumber(stats.total)} akun terdaftar
            </Badge>}
          </div>
        </CardContent>
        {advancedOpen && <CardContent id="account-advanced-filters" className="grid gap-3 border-t p-4 sm:grid-cols-2 lg:grid-cols-3">
          <FilterSelect label="Lini layanan" value={filters.service_line} options={serviceOptions} onChange={(value) => changeFilter("service_line", value)} />
          <FilterSelect label="Perangkat" value={filters.device_bound} options={deviceOptions} onChange={(value) => changeFilter("device_bound", value)} />
          <FilterSelect label="Cakupan peran" value={filters.access_scope} options={scopeOptions} onChange={(value) => changeFilter("access_scope", value)} />
          <div className="grid gap-1 text-sm"><span>Lokasi pemberian peran</span>
            <OfficePicker ariaLabel="Lokasi pemberian peran" placeholder="Semua lokasi pemberian peran" value={filters.office_id} params={{ organization_id: organization || undefined }} onChange={(value) => changeFilter("office_id", value)} />
            <span className="text-xs text-muted-foreground">Khusus akun yang diberi peran langsung di lokasi ini. Untuk penempatan karyawan, gunakan Lokasi kerja.</span>
          </div>
          <div className="grid gap-1">
            <FilterSelect label="Login terakhir" value={filters.last_login} options={loginOptions} onChange={(value) => changeFilter("last_login", value)} />
            <span className="text-xs text-muted-foreground">Riwayat tersedia sejak pencatatan login diaktifkan.</span>
          </div>
          {canFilterOrg && <div className="grid gap-1 text-sm"><span>Organisasi</span>
            <OrganizationPicker ariaLabel="Filter organisasi" value={organization}
              onChange={(value) => changeFilter("organization_id", value)} placeholder="Semua organisasi" />
          </div>}
        </CardContent>}
        {hasFilters && (
          <CardContent className="flex flex-wrap items-center gap-2 border-t p-4">
            {activeFilters.map(([name, label, value]) => value && <Button size="sm" variant="outline" key={name}
              aria-label={`Hapus filter ${label}`} onClick={() => changeFilter(name, "")}>{label} · {value} ×</Button>)}
            <Button size="sm" variant="ghost" onClick={resetFilters}>Reset filter</Button>
            {!!usersQuery.data && <span className="text-sm text-muted-foreground">{usersQuery.data.total} akun ditemukan</span>}
          </CardContent>
        )}
      </Card>

      <Card className="overflow-hidden border-slate-200 bg-white">
        <CardContent className="p-0">
          {usersQuery.isError ? (
            <div className="p-4"><Alert variant="destructive"><div className="space-y-2"><p>{(usersQuery.error as Error).message}</p><Button size="sm" variant="outline" onClick={() => usersQuery.refetch()}>Coba lagi</Button></div></Alert></div>
          ) : usersQuery.isPending ? (
            <div className="p-4"><LoadingBlock label="Memuat pengguna..." /></div>
          ) : users.length ? (
            <>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[57rem] text-sm">
                  <thead className="border-b border-slate-200 bg-slate-100 text-left text-xs uppercase tracking-wide text-slate-600">
                    <tr>
                      <th scope="col" className="px-4 py-3 font-medium">Pengguna</th>
                      <th scope="col" className="px-4 py-3 font-medium">Peran</th>
                      <th scope="col" className="px-4 py-3 font-medium">Lokasi &amp; cakupan</th>
                      <th scope="col" className="px-4 py-3 font-medium">Karyawan</th>
                      <th scope="col" className="px-4 py-3 font-medium">Status</th>
                      <th scope="col" className="px-4 py-3 font-medium">Login terakhir</th>
                      <th scope="col" className="px-4 py-3 text-right font-medium">Aksi</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {users.map((user) => {
                      const globalAdmin = user.roles.some(role => role.name === "super_admin");
                      const self = user.id === session?.permissions.user_id;
                      const protectedAdmin = globalAdmin && !isSuperAdmin;
                      const lead = user.roles.some(({ name }) => ["supervisor", "squad_leader", "korlap"].includes(name));
                      return (
                        <tr key={user.id} className="hover:bg-slate-50">
                          <td className="px-4 py-3">
                            <div className="flex items-center gap-3">
                              <span aria-hidden="true" className={cn("flex size-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
                                lead ? "bg-amber-100 text-amber-900" : user.service_line === "security" ? "bg-teal-100 text-teal-900" : "bg-indigo-100 text-indigo-900"
                              )}>{initials(user.full_name)}</span>
                              <div className="min-w-0 break-words">
                                <p className="font-medium text-foreground">{user.full_name}</p>
                                <p className="text-xs text-muted-foreground">{user.email}</p>
                                {(canFilterOrg || isSuperAdmin) && user.organization_name && <p className="text-xs text-muted-foreground">{user.organization_name}</p>}
                              </div>
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap gap-1">
                              {user.roles.length ? user.roles.map((r, i) => (
                                <Badge key={r.id ?? i} variant={["supervisor", "squad_leader", "korlap"].includes(r.name) ? "warning" : r.name === "hr_admin" ? "default" : "secondary"}>{ROLE_LABELS[r.name] ?? r.name}</Badge>
                              )) : <span className="text-muted-foreground">Belum ada peran</span>}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <p className="font-medium text-slate-900">{user.work_office_names?.join(", ") || "—"}</p>
                            {user.roles.map((grant, index) => <p key={grant.id ?? index} className="mt-0.5 text-xs text-muted-foreground">{grantLabel(grant)}</p>)}
                          </td>
                          <td className="px-4 py-3">
                            {user.employee_name ? (
                              <div>
                                <p className="font-medium">{user.employee_name}</p>
                                <p className="font-mono text-xs text-muted-foreground">{user.employee_number ?? "—"}</p>
                                {user.service_line && <p className="text-xs text-muted-foreground">{serviceOptions[user.service_line as keyof typeof serviceOptions] ?? user.service_line}</p>}
                              </div>
                            ) : (
                              <span className="text-muted-foreground">—</span>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            <Badge variant={user.is_active ? "success" : "secondary"}>{user.is_active ? "Aktif" : "Nonaktif"}</Badge>
                            {user.device_bound != null && <p className="mt-1 text-xs text-muted-foreground">{user.device_bound ? "Perangkat terikat" : "Perangkat belum terikat"}</p>}
                          </td>
                          <td className="px-4 py-3 text-xs tabular-nums">
                            {user.last_login_at ? `${loginFormatter.format(new Date(user.last_login_at))} ${zoneLabel(DEFAULT_TIMEZONE)}` : "Belum tercatat"}
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex flex-wrap justify-end gap-1">
                              <Button size="sm" variant="ghost" className="bg-indigo-100 text-indigo-900 hover:bg-indigo-200" aria-label={`Kelola peran ${user.full_name}`} onClick={() => setRoleTarget(user)}>Kelola peran</Button>
                              {globalAdmin && isSuperAdmin && !self && (
                                <Button size="sm" variant="outline" aria-label={`Edit email ${user.full_name}`}
                                  onClick={() => { emailMutation.reset(); setLoginEmail(user.email); setEmailTarget(user); }}>
                                  Edit email
                                </Button>
                              )}
                              <Button size="sm" variant="ghost" disabled={self || protectedAdmin} aria-label={user.is_active ? "Nonaktifkan" : "Aktifkan"} data-tooltip={user.is_active ? "Nonaktifkan akun" : "Aktifkan akun"} onClick={() => setStatusTarget(user)}>
                                {user.is_active ? <UserX className="size-4" /> : <UserCheck className="size-4" />}
                              </Button>
                              <Button size="sm" variant="ghost" disabled={protectedAdmin} aria-label="Reset password" data-tooltip="Reset kata sandi" onClick={() => { setResetTarget(user); setNewPassword(""); }}>
                                <KeyRound className="size-4" />
                              </Button>
                              {(isSuperAdmin || canBulk) && user.is_active && !self
                                && user.roles.some(role => role.name !== "employee")
                                && !protectedAdmin && (
                                <Button size="sm" variant="outline" aria-label={`Kelola 2FA ${user.full_name}`}
                                  onClick={() => setMfaTarget(user)}>
                                  <ShieldCheck className="size-4" /> 2FA
                                </Button>
                              )}
                              {(isSuperAdmin || canBulk) && !protectedAdmin && (
                                <Button size="sm" variant="ghost" className="bg-indigo-100 text-indigo-900 hover:bg-indigo-200" aria-label={`Kelola perangkat ${user.full_name}`} data-tooltip="Kelola perangkat" onClick={() => {
                                  resetDeviceMutation.reset();
                                  setDeviceResetReason("");
                                  setDeviceTarget(user);
                                }}>
                                  <Smartphone className="size-4" />
                                </Button>
                              )}
                              <Button size="sm" variant="ghost" disabled={self || protectedAdmin} aria-label="Hapus" data-tooltip="Hapus akun" onClick={() => setDeleteTarget(user)}>
                                <Trash2 className="size-4 text-destructive" />
                              </Button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="border-t p-3"><Pagination result={usersQuery.data} page={page} onPageChange={setPage} /></div>
            </>
          ) : (
            <div className="p-4"><EmptyState
              kind={hasFilters ? "filtered" : "no_data"}
              title={hasFilters ? "Tidak ada akun yang cocok" : "Belum ada pengguna"}
              description={filters.office_id
                ? "Filter lokasi pemberian peran hanya mencari peran langsung. Untuk mencari karyawan yang ditempatkan di lokasi ini, gunakan Lokasi kerja."
                : hasFilters ? "Ubah atau reset filter untuk melihat akun lain." : "Akun yang dibuat akan muncul di sini."}
              action={filters.office_id && !filters.work_office_id
                ? <Button variant="outline" onClick={useAccessLocationAsWorkLocation}>Cari berdasarkan lokasi kerja</Button>
                : hasFilters ? <Button variant="outline" onClick={resetFilters}>Reset filter hasil</Button> : undefined}
            /></div>
          )}
        </CardContent>
      </Card>

      {mfaTarget && <UserMfaDialog account={mfaTarget} onClose={() => setMfaTarget(null)} />}
      {roleTarget && <AccountRoleDialog key={roleTarget.id} account={roleTarget}
        canEdit={roleTarget.id !== session?.permissions.user_id && (isSuperAdmin || !roleTarget.roles.some((grant) => grant.name === "super_admin"))}
        superAdmin={isSuperAdmin} multiOrg={canFilterOrg || isSuperAdmin} onClose={() => setRoleTarget(undefined)} />}
      {bulkOpen && canBulk && <BulkAccountDialog scopeKey={session?.permissions.user_id ?? sessionOrgId}
        organizations={bulkOrganizations.data?.items ?? (sessionOrgId ? [{ id: sessionOrgId, name: "Organisasi Anda" }] : [])}
        initialOrganization={sessionOrgId} onClose={() => setBulkOpen(false)}
        onCreated={() => { void queryClient.invalidateQueries({ queryKey: ["admin-users"] }); void queryClient.invalidateQueries({ queryKey: ["employees"] }); }} />}

      <Dialog open={!!emailTarget} onOpenChange={open => { if (!open && !emailMutation.isPending) setEmailTarget(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Edit email login Super Admin</DialogTitle>
            <DialogDescription>{emailTarget?.full_name} · {emailTarget?.email}</DialogDescription>
          </DialogHeader>
          <form className="space-y-4" onSubmit={event => {
            event.preventDefault();
            if (emailTarget) emailMutation.mutate(emailTarget.id);
          }}>
            <label className="block text-sm">Email login baru
              <Input type="email" required maxLength={255} autoComplete="off" value={loginEmail}
                onChange={e => setLoginEmail(e.target.value)} />
            </label>
            <p className="text-sm">Semua sesi akun ini akan dicabut. Passkey dan alamat terverifikasi untuk pemulihan tetap sama.</p>
            {emailMutation.isError && <p role="alert" className="text-sm text-destructive">{emailMutation.error.message}</p>}
            <DialogFooter>
              <Button type="button" variant="outline" disabled={emailMutation.isPending} onClick={() => setEmailTarget(null)}>Batal</Button>
              <Button type="submit" disabled={emailMutation.isPending || !loginEmail.trim() || loginEmail.trim().toLowerCase() === emailTarget?.email}>Simpan email</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Tambah Pengguna Baru</DialogTitle>
            <DialogDescription>Buat akun dan tentukan peran serta lokasi penempatannya.</DialogDescription>
          </DialogHeader>
          <div className="grid gap-4">
            <Field label="Nama Lengkap">
              <Input aria-label="Nama Lengkap" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="Contoh: Budi Santoso" />
            </Field>
            <Field label="Email">
              <Input aria-label="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="nama@perusahaan.com" />
            </Field>
            <Field label="Password sementara" hint="Minimal 12 karakter, kombinasi huruf besar, kecil, angka, dan simbol.">
              <Input aria-label="Password sementara" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </Field>
            {isSuperAdmin ? (
              <Field label="Perusahaan">
                <OrganizationPicker ariaLabel="Perusahaan" value={form.organization_id} onChange={(value) => setForm({ ...form, organization_id: value, office_id: "" })} placeholder="Pilih perusahaan…" />
              </Field>
            ) : null}
            <Field label="Peran">
              <Select aria-label="Peran" value={form.role} onChange={(e) => { setGlobalConfirmed(false); setForm({ ...form, role: e.target.value, office_id: "" }); }}>
                {availableRoles.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
              </Select>
            </Field>
            {selectedRole.needsOffice ? (
              <Field label="Site / Cabang" hint="Lokasi penempatan supervisor.">
                <OfficePicker ariaLabel="Site / Cabang" value={form.office_id} onChange={(value) => setForm({ ...form, office_id: value })} placeholder="Pilih site / cabang…" />
              </Field>
            ) : null}
            {creatingSuperAdmin ? (
              <label className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
                <input className="mt-1" type="checkbox" checked={globalConfirmed} onChange={e => setGlobalConfirmed(e.target.checked)} />
                Saya memberikan akses penuh ke semua perusahaan. Akun ini tidak terhubung ke karyawan. Saat 2FA web aktif, daftarkan Passkey melalui tombol 2FA.
              </label>
            ) : <Field label="Karyawan (wajib)">
              <EmployeePicker ariaLabel="Karyawan" value={form.employee_id} onChange={(value) => setForm({ ...form, employee_id: value })} placeholder="Pilih karyawan" params={{ has_account: false }} />
            </Field>}
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
              Akun langsung aktif
            </label>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>Batal</Button>
            <Button disabled={!canSubmit || createMutation.isPending} onClick={() => createMutation.mutate()}>
              {createMutation.isPending ? "Menyimpan..." : "Buat Akun"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ConfirmDialog
        open={Boolean(statusTarget)}
        onOpenChange={(open) => !open && setStatusTarget(null)}
        title={statusTarget?.is_active ? "Nonaktifkan akun" : "Aktifkan akun"}
        description={statusTarget ? `${statusTarget.full_name} (${statusTarget.email}) akan ${statusTarget.is_active ? "dinonaktifkan. Semua sesi aktifnya akan dicabut." : "diaktifkan."}` : ""}
        confirmLabel={statusTarget?.is_active ? "Nonaktifkan" : "Aktifkan"}
        destructive={Boolean(statusTarget?.is_active)}
        onConfirm={() => statusTarget && statusMutation.mutate({ id: statusTarget.id, is_active: !statusTarget.is_active })}
        pending={statusMutation.isPending}
      />
      <Dialog
        open={Boolean(resetTarget)}
        onOpenChange={(open) => {
          if (!open) {
            setResetTarget(null);
            setNewPassword("");
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Reset password</DialogTitle>
            <DialogDescription>
              {resetTarget ? `Masukkan password baru untuk ${resetTarget.full_name} (${resetTarget.email}). Semua sesi aktif akan dicabut.` : ""}
            </DialogDescription>
          </DialogHeader>
          <Field label="Password baru" hint="Minimal 12 karakter, dengan huruf besar, huruf kecil, angka, dan simbol.">
            <Input
              aria-label="Password baru"
              type="password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
            />
          </Field>
          <DialogFooter>
            <Button variant="outline" onClick={() => { setResetTarget(null); setNewPassword(""); }}>Batal</Button>
            <Button disabled={!canResetPassword || resetPasswordMutation.isPending} onClick={() => resetPasswordMutation.mutate()}>
              {resetPasswordMutation.isPending ? "Mereset..." : "Reset password"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={Boolean(deviceTarget)} onOpenChange={(open) => {
        if (!open && !resetDeviceMutation.isPending) setDeviceTarget(null);
      }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Perangkat terikat</DialogTitle>
            <DialogDescription>{deviceTarget?.full_name} ({deviceTarget?.email})</DialogDescription>
          </DialogHeader>
          {deviceQuery.isPending ? (
            <p role="status" className="text-sm">Memuat status perangkat...</p>
          ) : deviceQuery.isError ? (
            <div className="space-y-2">
              <p role="alert" className="text-sm text-destructive">{deviceQuery.error.message}</p>
              <Button variant="outline" onClick={() => void deviceQuery.refetch()}>Coba lagi</Button>
            </div>
          ) : deviceQuery.data?.verified ? (
            <p>Perangkat terverifikasi {deviceQuery.data.status === "suspended" ? "ditangguhkan" : "aktif"}. Gunakan Manajemen Perangkat untuk mengelola akses.</p>
          ) : deviceQuery.data ? (
            <>
              <p className="text-sm">Perangkat aktif · {deviceQuery.data.device_label || deviceQuery.data.device_platform || "Nama tidak tersedia"}</p>
              <Field label="Alasan reset" hint="Reset mengakhiri semua sesi akun ini. Login berikutnya akan mengikat ponsel yang digunakan.">
                <Input
                  aria-label="Alasan reset"
                  maxLength={500}
                  value={deviceResetReason}
                  disabled={resetDeviceMutation.isPending}
                  onChange={(event) => setDeviceResetReason(event.target.value)}
                />
              </Field>
              {resetDeviceMutation.isError && (
                <p role="alert" className="text-sm text-destructive">{resetDeviceMutation.error.message}</p>
              )}
            </>
          ) : (
            <p className="text-sm">Belum ada perangkat yang terikat.</p>
          )}
          <DialogFooter>
            <Button variant="outline" disabled={resetDeviceMutation.isPending} onClick={() => setDeviceTarget(null)}>Tutup</Button>
            {deviceQuery.data && !deviceQuery.data.verified && !deviceQuery.isError && (
              <Button
                variant="destructive"
                disabled={deviceResetReason.trim().length < 3 || deviceQuery.isFetching || resetDeviceMutation.isPending}
                onClick={() => resetDeviceMutation.mutate({ id: deviceUserId, reason: deviceResetReason.trim() })}
              >
                {resetDeviceMutation.isPending ? "Mereset..." : "Reset perangkat"}
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title="Hapus akun pengguna"
        description={deleteTarget?.roles.some(role => role.name === "super_admin")
          ? `Hapus Super Admin ${deleteTarget.email}? Seluruh akses dan sesi akan dicabut. Riwayat audit dipertahankan.`
          : deleteTarget ? `Hapus ${deleteTarget.full_name} (${deleteTarget.email})? Karyawan yang terhubung tidak akan dihapus, hanya tautannya.` : ""}
        confirmLabel="Hapus akun"
        destructive
        onConfirm={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
        pending={deleteMutation.isPending}
      />
    </div>
  );
}

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="grid gap-1.5">
      <span className="text-sm font-medium">{label}</span>
      {children}
      {hint ? <span className="text-xs text-muted-foreground">{hint}</span> : null}
    </div>
  );
}


function FilterSelect({ label, value, options, onChange }: {
  label: string; value: string; options: Record<string, string>; onChange: (value: string) => void;
}) {
  return <label className="grid gap-1 text-sm">{label}
    <Select value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">Semua</option>
      {Object.entries(options).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
    </Select>
  </label>;
}
