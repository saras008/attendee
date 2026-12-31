"use client";

import { employmentLabels, saveIdentity } from "@/components/employees/identity";
import { SERVICE_LINE_LABELS } from "@/lib/operational-copy";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Columns3, Ellipsis, MapPin, MapPinOff, Plus, Search, Upload, UserCheck, Users, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { MetricCard, metricTones } from "@/components/shared/metric-card";
import { PageHeader } from "@/components/shared/page-header";
import { DataTable, type DataTableColumn } from "@/components/shared/data-table";
import { EmployeeImportDialog } from "@/components/employees/employee-import-dialog";
import { BulkAccountDialog } from "@/components/employees/bulk-account-dialog";
import { DepartmentPicker, PositionPicker } from "@/components/shared/entity-pickers";
import { Pagination } from "@/components/shared/pagination";
import { StatusBadge } from "@/components/shared/status-badge";
import { Badge } from "@/components/ui/badge";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from "@/components/ui/dialog";
import { Alert, EmptyState } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/hooks/use-session";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Employee, EmployeeOverviewData, Organization, Paginated } from "@/lib/api/types";
import { formatNumber } from "@/lib/utils";

const employeeSchema = z.object({
  employee_number: z.string().min(1, "Nomor karyawan wajib diisi").regex(/^[A-Za-z0-9_-]+$/, "Gunakan huruf, angka, garis bawah, atau tanda hubung"),
  full_name: z.string().min(1, "Nama lengkap wajib diisi"),
  email: z.email("Masukkan email yang valid").or(z.literal("")),
  phone: z.string(),
  hire_date: z.string(),
  employment_type: z.enum(["full_time", "part_time", "contract", "intern"]),
  employment_status: z.enum(["active", "onboarding", "on_leave", "terminated", "draft", "suspended", "exiting", "archived"]),
  service_line: z.enum(["security", "cleaning", "manpower", "driver"]),
  department_id: z.string().optional(),
  position_id: z.string().optional(),
});

type EmployeeValues = z.infer<typeof employeeSchema>;

const EMPLOYMENT_TYPE_LABELS: Record<string, string> = {
  full_time: "Penuh waktu",
  part_time: "Paruh waktu",
  contract: "Kontrak",
  intern: "Magang",
};

export default function EmployeesPage() {
  const { session, can } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [withoutAccount, setWithoutAccount] = useState(false);
  const [showContract, setShowContract] = useState(false);
  const [showEmail, setShowEmail] = useState(false);
  const [serviceLine, setServiceLine] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [bulkAccountsOpen, setBulkAccountsOpen] = useState(false);
  const [createdEmployeeId, setCreatedEmployeeId] = useState<string | null>(null);
  const [organizationId, setOrganizationId] = useState("");
  const [filterOrgId, setFilterOrgId] = useState("");
  const debouncedSearch = useDebouncedValue(search);

  const isSuperAdmin = Boolean(session?.permissions.is_super_admin);
  const isHrAdmin = !isSuperAdmin && Boolean(session?.permissions.roles.includes("hr_admin"));
  const readAllowed = can("employees.read");
  const metricsAllowed = can("employees.metrics.read");
  const writeAllowed = can("employees.write") && !isSuperAdmin;
  const importAllowed = can("employees.import");
  const accountAllowed = can("accounts.manage") && !isSuperAdmin;
  const canBulkCreate = isHrAdmin && accountAllowed;
  const filterWithoutAccount = canBulkCreate && withoutAccount;
  const defaultOrgId = session?.permissions.organization_id ?? "";
  const effectiveOrgId = isSuperAdmin ? organizationId : defaultOrgId;
  const accessScopeKey = JSON.stringify({
    userId: session?.permissions.user_id,
    roles: session?.permissions.roles.slice().sort(),
    organizationIds: session?.permissions.organization_ids.slice().sort(),
    officeIds: session?.permissions.office_ids.slice().sort(),
    employeeId: session?.permissions.employee_id,
  });

  const organizationsQuery = useQuery({
    queryKey: ["organizations", "employee-create", isSuperAdmin ? "all" : defaultOrgId],
    queryFn: () => api.get<Paginated<Organization>>(endpoints.organizations.list, { params: { page: 1, page_size: 100 } }),
    enabled: Boolean(createOpen && isSuperAdmin),
  });

  const overviewQuery = useQuery({
    queryKey: ["employees", "overview", accessScopeKey],
    queryFn: () => api.get<EmployeeOverviewData>(endpoints.employees.overview),
    enabled: metricsAllowed,
  });

  const form = useForm<EmployeeValues>({
    resolver: zodResolver(employeeSchema),
    defaultValues: {
      employee_number: "",
      full_name: "",
      email: "",
      phone: "",
      hire_date: "",
      employment_type: "full_time",
      employment_status: "active",
      service_line: "security",
      department_id: "",
      position_id: "",
    },
  });

  const watchedDepartmentId = useWatch({ control: form.control, name: "department_id" }) ?? "";
  const watchedPositionId = useWatch({ control: form.control, name: "position_id" }) ?? "";

  const query = useQuery({
    queryKey: ["employees", accessScopeKey, page, debouncedSearch, status, serviceLine, filterWithoutAccount, isSuperAdmin ? filterOrgId : ""],
    queryFn: () =>
      api.get<Paginated<Employee>>(endpoints.employees.list, {
        params: {
          page,
          page_size: 20,
          search: debouncedSearch || undefined,
          status: status || undefined,
          service_line: serviceLine || undefined,
          has_account: filterWithoutAccount ? false : undefined,
          organization_id: isSuperAdmin ? filterOrgId || undefined : undefined,
        },
      }),
    enabled: readAllowed,
  });

  const createMutation = useMutation({
    mutationFn: (values: EmployeeValues) => {
      if (!effectiveOrgId) throw new Error("Organisasi wajib dipilih");
      return saveIdentity(reviewed => api.post<Employee>(endpoints.employees.create, {
        identity_reviewed: reviewed,
        ...values,
        email: values.email || undefined,
        phone: values.phone || undefined,
        hire_date: values.hire_date || undefined,
        employment_type: values.employment_type || undefined,
        department_id: values.department_id || undefined,
        position_id: values.position_id || undefined,
      }, { params: { organization_id: effectiveOrgId } }));
    },
    onSuccess: async (created) => {
      await queryClient.invalidateQueries({ queryKey: ["employees"] });
      setCreateOpen(false);
      setOrganizationId("");
      form.reset();
      setCreatedEmployeeId(created.id ?? null);
      toast({ title: "Karyawan berhasil ditambahkan", variant: "success" });
    },
    onError: (error) => toast({ title: "Gagal menambahkan karyawan", description: error.message, variant: "error" }),
  });

  const columns: DataTableColumn<Employee>[] = [
    {
      key: "full_name",
      header: "Karyawan",
      className: "min-w-56",
      cell: (row) => (
        <div className="flex items-center gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-blue-50 text-xs font-semibold text-blue-800" aria-hidden="true">
            {row.full_name.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0]).join("").toLocaleUpperCase("id-ID")}
          </span>
          <div className="min-w-0">
            <Link href={`/employees/${row.id}`} className="font-semibold text-slate-900 hover:text-blue-700 hover:underline">
              {row.full_name}
            </Link>
            <p className="text-xs tabular-nums text-slate-500">{row.employee_number}</p>
            {isHrAdmin && showEmail && row.email ? <p className="max-w-52 truncate text-xs text-slate-500" title={row.email}>{row.email}</p> : null}
          </div>
        </div>
      ),
    },
    {
      key: "placement",
      header: "Jabatan & Divisi",
      className: "min-w-44",
      cell: (row) => (
        <div className="space-y-1">
          <p className="font-medium text-slate-800">{row.position_name ?? "Jabatan belum diisi"}</p>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
            <span>{row.department_name ?? "Divisi belum diisi"}</span>
            {row.service_line ? <Badge variant="secondary">{SERVICE_LINE_LABELS[row.service_line] ?? row.service_line}</Badge> : null}
          </div>
        </div>
      ),
    },
    {
      key: "primary_office",
      header: "Lokasi utama",
      className: "min-w-40",
      cell: (row) => (
        <div className="space-y-1">
          {row.primary_office_name ? (
            <div className="flex items-start gap-1.5 text-slate-700">
              <MapPin aria-hidden="true" className="mt-0.5 size-3.5 shrink-0 text-slate-400" />
              <span>{row.primary_office_name}</span>
            </div>
          ) : isHrAdmin && writeAllowed ? (
            <Link href={`/employees/${row.id}?tab=assignments`} className="text-xs font-medium text-blue-700 hover:underline">Atur lokasi utama</Link>
          ) : <span className="text-xs text-slate-500">—</span>}
          {isSuperAdmin && row.organization_name && <p className="text-xs text-slate-500">{row.organization_name}</p>}
        </div>
      ),
    },
    ...(showContract ? [{
      key: "employment_type",
      header: "Kontrak",
      cell: (row: Employee) => EMPLOYMENT_TYPE_LABELS[row.employment_type ?? ""] ?? row.employment_type ?? "—",
    }] : []),
    {
      key: "status",
      header: "Status kerja",
      className: "whitespace-nowrap",
      cell: (row) => row.employment_status
        ? <Badge variant={row.employment_status === "active" ? "success" : "warning"}>{employmentLabels[row.employment_status] ?? row.employment_status}</Badge>
        : <StatusBadge value={row.status} />,
    },
    {
      key: "account",
      header: "Akun",
      className: "whitespace-nowrap",
      cell: (row) => !isHrAdmin ? <span>Akses terbatas</span> : row.user_id ? <Badge variant="success">Terhubung</Badge> : (
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="warning">Belum ada akun</Badge>
          {accountAllowed && (
            <Link className="text-xs font-medium text-blue-700 hover:underline" href={`/employees/${row.id}?tab=account`}>Buat akun</Link>
          )}
        </div>
      ),
    },
    {
      key: "actions",
      header: "Aksi",
      headClassName: "text-right",
      className: "text-right",
      cell: (row) => (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" aria-label={`Aksi untuk ${row.full_name}`}><Ellipsis aria-hidden="true" /></Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem asChild><Link href={`/employees/${row.id}`}>Lihat profil</Link></DropdownMenuItem>
            {accountAllowed && (
              <DropdownMenuItem asChild>
                <Link href={`/employees/${row.id}?tab=account`}>{row.user_id ? "Akun dan hak akses" : "Buat akun"}</Link>
              </DropdownMenuItem>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
      ),
    },
  ];

  if (!readAllowed) {
    return (
      <div className="space-y-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Karyawan</h1>
          <p className="mt-1 text-sm text-muted-foreground">Direktori karyawan internal</p>
        </div>
        <EmptyState
          title="Direktori karyawan tidak tersedia"
          description="Pengguna klien dapat memantau cakupan layanan dari Portal Klien. Identitas karyawan tidak dibagikan di sana."
        />
      </div>
    );
  }

  const overview = overviewQuery.data;
  const activeFilters = [
    { id: "search", label: search.trim(), clear: () => setSearch("") },
    { id: "status", label: status ? (status === "active" ? "Aktif" : "Nonaktif") : "", clear: () => setStatus("") },
    { id: "service", label: SERVICE_LINE_LABELS[serviceLine] ?? "", clear: () => setServiceLine("") },
    { id: "organization", label: isSuperAdmin && filterOrgId
      ? overview?.organizations.find((org) => org.organization_id === filterOrgId)?.organization_name ?? "Organisasi dipilih" : "",
      clear: () => setFilterOrgId("") },
    { id: "account", label: filterWithoutAccount ? "Belum ada akun" : "", clear: () => setWithoutAccount(false) },
  ].filter((filter) => filter.label);

  const activeShare = overview && overview.total_employees > 0
    ? `${Math.round((overview.active_employees / overview.total_employees) * 100)}% dari total karyawan`
    : "Belum ada data karyawan";

  return (
    <div className="space-y-6">
      <PageHeader compact title="Karyawan" description={
        isSuperAdmin
          ? "Roster operasional lintas organisasi. Kontak pribadi dan detail sensitif disembunyikan; HR mengelola data karyawan."
          : isHrAdmin
            ? "Kelola data induk, penugasan, kontrak, dan status aktif karyawan di organisasi Anda."
            : "Roster hanya-baca yang dibatasi pada tim atau lokasi yang ditugaskan kepada Anda."
      } />

      {metricsAllowed ? (
        overviewQuery.isError ? (
          <Alert variant="destructive">
            <div className="flex items-center justify-between gap-3">
              <p>{(overviewQuery.error as Error).message}</p>
              <Button size="sm" variant="outline" onClick={() => overviewQuery.refetch()}>Coba lagi</Button>
            </div>
          </Alert>
        ) : !overview ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 4 }, (_, index) => <Card key={index} className="h-28 animate-pulse bg-muted/40" />)}
          </div>
        ) : (
          <section aria-label="Ringkasan karyawan" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard icon={Users} label="Total karyawan" value={formatNumber(overview.total_employees)} detail="Di seluruh organisasi dalam cakupan" tone={metricTones.blue} />
            <MetricCard icon={UserCheck} label="Karyawan aktif" value={formatNumber(overview.active_employees)} detail={activeShare} tone={metricTones.green} />
            <MetricCard icon={MapPinOff} label="Belum ditempatkan" value={formatNumber(overview.employees_without_office)} detail="Belum memiliki lokasi operasional" tone={metricTones.orange} />
            <MetricCard icon={Building2} label="Organisasi aktif" value={formatNumber(overview.organizations_active)} detail={`dari ${formatNumber(overview.organizations_total)} organisasi terdaftar`} tone={metricTones.violet} />
          </section>
        )
      ) : null}

      {createdEmployeeId && accountAllowed ? (
        <Alert variant="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm">
              Karyawan berhasil dibuat. Buat akun login agar ia bisa mengakses aplikasi.
            </p>
            <div className="flex items-center gap-2">
              <Button asChild size="sm">
                <Link href={`/employees/${createdEmployeeId}?tab=account`}>Buat akun</Link>
              </Button>
              <Button size="sm" variant="outline" onClick={() => setCreatedEmployeeId(null)}>
                Nanti
              </Button>
            </div>
          </div>
        </Alert>
      ) : null}

      <Card className="border-slate-200 shadow-sm">
        <CardContent className="flex flex-col gap-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
              <div className="relative w-full max-w-sm flex-1">
                <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" aria-hidden="true" />
                <Input
                  className="pl-9"
                  type="search"
                  placeholder="Cari nama atau nomor karyawan..."
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value);
                    setPage(1);
                  }}
                  aria-label="Cari karyawan"
                />
              </div>
              <Select
                className="sm:w-44"
                aria-label="Filter status karyawan"
                value={status}
                onChange={(event) => {
                  setStatus(event.target.value);
                  setPage(1);
                }}
              >
                <option value="">Semua status</option>
                <option value="active">Aktif</option>
                <option value="inactive">Nonaktif</option>
              </Select>
              <Select
                className="sm:w-44"
                aria-label="Filter jenis jasa"
                value={serviceLine}
                onChange={(event) => {
                  setServiceLine(event.target.value);
                  setPage(1);
                }}
              >
                <option value="">Semua jenis jasa</option>
                {Object.entries(SERVICE_LINE_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </Select>
              {isSuperAdmin ? (
                <Select
                  className="sm:w-64"
                  aria-label="Filter organisasi"
                  value={filterOrgId}
                  onChange={(event) => {
                    setFilterOrgId(event.target.value);
                    setPage(1);
                  }}
                >
                  <option value="">Semua organisasi</option>
                  {(overview?.organizations ?? []).map((organization) => (
                    <option key={organization.organization_id} value={organization.organization_id}>
                      {organization.organization_name}
                    </option>
                  ))}
                </Select>
              ) : null}
            </div>
            <div className="flex flex-wrap gap-2">
              {canBulkCreate && (
                <Button variant="outline" onClick={() => setBulkAccountsOpen(true)} disabled={!overview?.organizations.length}>
                  <Users aria-hidden="true" /> Buat akun massal
                </Button>
              )}
              {importAllowed && (
                <Button variant="outline" onClick={() => setImportOpen(true)}
                  disabled={!overview?.organizations.length}>
                  <Upload aria-hidden="true" /> Impor karyawan
                </Button>
              )}
              {writeAllowed && (
                <Button onClick={() => setCreateOpen(true)} className="shrink-0 bg-blue-700 hover:bg-blue-800">
                  <Plus /> Tambah karyawan
                </Button>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
            <div className="flex flex-wrap items-center gap-2">
              {canBulkCreate && (
                <Button size="sm" variant={filterWithoutAccount ? "secondary" : "ghost"}
                  aria-pressed={filterWithoutAccount} onClick={() => { setWithoutAccount(!withoutAccount); setPage(1); }}>
                  Belum ada akun
                </Button>
              )}
              {activeFilters.map(({ id, label, clear }) => (
                <Button key={id} size="sm" variant="outline" className="max-w-56 rounded-full"
                  aria-label={`Hapus filter ${label}`} onClick={() => { clear(); setPage(1); }}>
                  <span className="truncate">{label}</span><X aria-hidden="true" className="size-3" />
                </Button>
              ))}
              {activeFilters.length > 1 && <Button size="sm" variant="ghost" onClick={() => {
                activeFilters.forEach((filter) => filter.clear());
                setPage(1);
              }}>Hapus semua filter</Button>}
            </div>
            <DropdownMenu>
              <DropdownMenuTrigger asChild><Button variant="outline" size="sm"><Columns3 aria-hidden="true" /> Kolom</Button></DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => setShowContract(!showContract)}>{showContract ? "Sembunyikan kontrak" : "Tampilkan kontrak"}</DropdownMenuItem>
                {isHrAdmin && <DropdownMenuItem onSelect={() => setShowEmail(!showEmail)}>{showEmail ? "Sembunyikan email" : "Tampilkan email"}</DropdownMenuItem>}
              </DropdownMenuContent>
            </DropdownMenu>
          </div>

          {query.isError ? (
            <Alert variant="destructive">
              <div className="space-y-2">
                <p>{(query.error as Error).message}</p>
                <Button size="sm" variant="outline" onClick={() => query.refetch()}>Coba lagi</Button>
              </div>
            </Alert>
          ) : query.isPending ? (
            <DataTable data={[]} columns={columns} isLoading />
          ) : query.data?.items.length ? (
            <div className="overflow-hidden rounded-md border border-slate-200">
              <DataTable data={query.data.items} columns={columns} getRowId={(row) => row.id} stickyHeader />
              <Pagination result={query.data} page={page} onPageChange={setPage} />
            </div>
          ) : (
            <EmptyState
              title="Karyawan tidak ditemukan"
              description={writeAllowed ? "Ubah filter atau tambahkan karyawan baru." : "Ubah filter atau hubungi HR untuk memperbarui roster."}
            />
          )}
        </CardContent>
      </Card>

      {isHrAdmin && accountAllowed && bulkAccountsOpen && (
        <BulkAccountDialog
          key={accessScopeKey}
          scopeKey={accessScopeKey}
          organizations={(overview?.organizations ?? []).map((item) => ({ id: item.organization_id, name: item.organization_name }))}
          initialOrganization={defaultOrgId}
          initialSearch={filterWithoutAccount ? search.trim() : undefined}
          initialService={filterWithoutAccount ? serviceLine : undefined}
          onClose={() => setBulkAccountsOpen(false)}
          onCreated={() => { setPage(1); void queryClient.invalidateQueries({ queryKey: ["employees"] }); }}
        />
      )}
      {importAllowed && importOpen && (
        <EmployeeImportDialog
          key={accessScopeKey}
          organizations={(overview?.organizations ?? []).map((item) => ({ id: item.organization_id, name: item.organization_name }))}
          initialOrganization={isSuperAdmin ? filterOrgId : defaultOrgId}
          onClose={() => setImportOpen(false)}
          onImported={(count) => {
            setPage(1);
            void queryClient.invalidateQueries({ queryKey: ["employees"] });
            toast({ title: `${count} profil karyawan berhasil diimpor`, variant: "success" });
          }}
        />
      )}
      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent className="max-w-xl overflow-hidden p-0">
          <div className="border-b border-slate-200 px-6 py-5">
            <DialogTitle className="text-xl font-semibold text-slate-900">Tambah Karyawan Baru</DialogTitle>
            <DialogDescription className="mt-1 text-sm text-slate-600">Tambahkan anggota baru ke direktori organisasi Anda.</DialogDescription>
          </div>

          <form
            className="flex flex-col gap-4 px-6 py-6"
            onSubmit={form.handleSubmit((values) => {
              if (!effectiveOrgId) {
                toast({ title: "Organisasi wajib dipilih", description: "Pilih organisasi karyawan sebelum menyimpan.", variant: "error" });
                return;
              }
              createMutation.mutate(values);
            })}
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
                Nomor karyawan
                <Input placeholder="Contoh: EMP-0142" className="font-mono" {...form.register("employee_number")} />
                <span className="text-xs font-normal text-slate-500">{form.formState.errors.employee_number?.message ?? "Harus unik dalam organisasi."}</span>
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
                Nama lengkap
                <Input placeholder="Contoh: Raka Pratama" {...form.register("full_name")} />
                <span className="text-xs font-normal text-slate-500">{form.formState.errors.full_name?.message ?? "Sesuai dokumen resmi."}</span>
              </label>
            </div>

            <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
              Organisasi
              {isSuperAdmin ? (
                <Select value={organizationId} onChange={(event) => setOrganizationId(event.target.value)} aria-label="Organisasi karyawan">
                  <option value="">Pilih organisasi</option>
                  {(organizationsQuery.data?.items ?? []).map((org) => (
                    <option key={org.id} value={org.id}>{org.name}{org.code ? ` (${org.code})` : ""}</option>
                  ))}
                </Select>
              ) : (
                <Input value={defaultOrgId ? "Organisasi Anda" : "Tidak ada cakupan organisasi"} disabled readOnly />
              )}
            </label>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
                Email kerja
                <Input type="email" inputMode="email" placeholder="nama@perusahaan.com" {...form.register("email")} />
                <span className="text-xs font-normal text-slate-500">{form.formState.errors.email?.message ?? "Dipakai untuk undangan dan notifikasi."}</span>
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
                Telepon
                <Input type="tel" inputMode="tel" placeholder="+62 812-0000-0000" {...form.register("phone")} />
              </label>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
                Tipe kontrak
                <Select {...form.register("employment_type")}>
                  <option value="full_time">Penuh waktu</option>
                  <option value="part_time">Paruh waktu</option>
                  <option value="contract">Kontrak</option>
                  <option value="intern">Magang</option>
                </Select>
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
                Tanggal masuk
                <Input type="date" {...form.register("hire_date")} />
              </label>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
                Divisi
                <DepartmentPicker
                  value={watchedDepartmentId}
                  onChange={(value) => form.setValue("department_id", value, { shouldDirty: true })}
                  ariaLabel="Divisi karyawan"
                  placeholder="Pilih divisi"
                />
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
                Jabatan
                <PositionPicker
                  value={watchedPositionId}
                  onChange={(value) => form.setValue("position_id", value, { shouldDirty: true })}
                  ariaLabel="Jabatan karyawan"
                  placeholder="Pilih jabatan"
                />
              </label>
            </div>

            <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
              Jenis jasa
              <Select {...form.register("service_line")}>
                {Object.entries(SERVICE_LINE_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </Select>
            </label>

            <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-800">
              Status
              <Select {...form.register("employment_status")}>
                {Object.entries(employmentLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </Select>
            </label>

            <div className="flex items-center justify-end gap-2 border-t border-slate-200 pt-4">
              <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>Batal</Button>
              <Button type="submit" disabled={createMutation.isPending} className="bg-blue-700 hover:bg-blue-800">
                {createMutation.isPending ? "Menyimpan…" : "Simpan Data"}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      {!writeAllowed ? (
        <p className="text-xs text-slate-500">
          {isSuperAdmin
            ? "Tampilan lintas organisasi ini hanya berisi field operasional; HR mengelola data karyawan."
            : "Peran Anda hanya memiliki akses baca ke data karyawan."}
        </p>
      ) : null}
    </div>
  );
}
