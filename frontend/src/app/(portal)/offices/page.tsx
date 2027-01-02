"use client";
import { PortalPic } from "@/components/dashboard/portal-pic";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Building2,
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  Handshake,
  Pencil,
  Plus,
  Search,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useState, type FormEvent } from "react";

import { MapPreviewAction } from "@/components/shared/map-preview";
import { ListControls, useListPage } from "@/components/shared/list-controls";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/hooks/use-session";
import { useOptions } from "@/components/layout/workspace";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Employee, Paginated } from "@/lib/api/types";
import { DEFAULT_TIMEZONE } from "@/lib/timezone";
import { cn } from "@/lib/utils";
import { ContractTerms } from "./contract-terms";

type ContractStatus = "aktif" | "perpanjangan" | "tanpa_kontrak";
type ServiceLine = "security" | "cleaning" | "manpower" | "driver";

type SiteRow = {
  version: string;
  id: string;
  code: string;
  site_name: string;
  region: string | null;
  address: string | null;
  latitude: number;
  longitude: number;
  geofence_radius: number;
  geofence_override_enabled: boolean;
  timezone: string;
  weekly_scheduled_minutes_limit: number;
  status: string;
  client_company_id: string | null;
  client_name: string | null;
  client_count: number;
  service_line: string | null;
  service_lines: string[];
  contract_status: ContractStatus;
  contract_reference: string | null;
  contract_start_date: string | null;
  contract_end_date: string | null;
  contract_active: boolean;
  pic_employee_id: string | null;
  pic_name: string | null;
  personnel_count: number;
  present_today: number;
  attendance_rate: number;
};

type SiteClientList = {
  kpis: {
    active_client_count: number;
    site_count: number;
    personnel_count: number;
    attendance_rate: number;
    expiring_contract_count: number;
  };
  regions: string[];
  items: SiteRow[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
};

type FormValues = {
  locationName: string;
  code: string;
  clientName: string;
  region: string;
  address: string;
  latitude: string;
  longitude: string;
  geofence: string;
  geofenceOverrideEnabled: boolean;
  timezone: string;
  weeklyScheduledMinutesLimit: string;
  status: "active" | "inactive";
  picEmployeeId: string;
  serviceLine: ServiceLine;
  contractReference: string;
  contractStartDate: string;
  contractEndDate: string;
  contractActive: boolean;
  serviceLines: ServiceLine[];
};

type DialogState = { mode: "create" } | { mode: "edit"; row: SiteRow } | null;

const PAGE_SIZE = 10;
const MANAGER_ROLES = ["super_admin", "hr_admin", "office_admin"];

const SERVICE_LINES: Array<{ value: ServiceLine; label: string }> = [
  { value: "security", label: "Security" },
  { value: "cleaning", label: "Cleaning" },
  { value: "manpower", label: "Manpower" },
  { value: "driver", label: "Driver" },
];

const TIMEZONES = [
  { value: "Asia/Jakarta", label: "WIB (UTC+7) — Jakarta/Sumatra/Java/Kalimantan Barat-Tengah" },
  { value: "Asia/Makassar", label: "WITA (UTC+8) — Sulawesi/Bali/Nusa Tenggara/Kalimantan Timur-Selatan-Utara" },
  { value: "Asia/Jayapura", label: "WIT (UTC+9) — Maluku/Papua" },
];

const CONTRACT_LABELS: Record<ContractStatus, string> = {
  aktif: "Aktif",
  perpanjangan: "Perpanjangan",
  tanpa_kontrak: "Tanpa kontrak",
};

const CONTRACT_VARIANTS: Record<ContractStatus, "success" | "warning" | "danger"> = {
  aktif: "success",
  perpanjangan: "warning",
  tanpa_kontrak: "danger",
};

const EMPTY_FORM: FormValues = {
  locationName: "",
  code: "",
  clientName: "",
  region: "",
  address: "",
  latitude: "",
  longitude: "",
  geofence: "100",
  geofenceOverrideEnabled: false,
  timezone: DEFAULT_TIMEZONE,
  weeklyScheduledMinutesLimit: "0",
  status: "active",
  picEmployeeId: "",
  serviceLine: "security",
  contractReference: "",
  contractStartDate: "",
  contractEndDate: "",
  contractActive: true,
  serviceLines: ["security"],
};

function formFromRow(row: SiteRow): FormValues {
  return {
    ...EMPTY_FORM,
    locationName: row.site_name,
    code: row.code,
    clientName: row.client_name ?? "",
    region: row.region ?? "",
    address: row.address ?? "",
    latitude: String(row.latitude),
    longitude: String(row.longitude),
    geofence: String(row.geofence_radius),
    geofenceOverrideEnabled: row.geofence_override_enabled,
    timezone: row.timezone,
    weeklyScheduledMinutesLimit: String(row.weekly_scheduled_minutes_limit),
    status: row.status === "inactive" ? "inactive" : "active",
    picEmployeeId: row.pic_employee_id ?? "",
    serviceLine: (row.service_line as ServiceLine | null) ?? "security",
    serviceLines: (row.service_lines ?? []).length
      ? (row.service_lines as ServiceLine[])
      : row.service_line
        ? [row.service_line as ServiceLine]
        : [],
    contractReference: row.contract_reference ?? "",
    contractStartDate: row.contract_start_date ?? "",
    contractEndDate: row.contract_end_date ?? "",
    contractActive: row.contract_active,
  };
}

function buildCreatePayload(form: FormValues) {
  return {
    site_name: form.locationName.trim(),
    code: form.code.trim().toUpperCase() || null,
    client_name: form.clientName.trim() || null,
    region: form.region.trim() || null,
    address: form.address.trim() || null,
    latitude: Number(form.latitude),
    longitude: Number(form.longitude),
    geofence_radius: Number(form.geofence),
    geofence_override_enabled: form.geofenceOverrideEnabled,
    timezone: form.timezone,
    weekly_scheduled_minutes_limit: Number(form.weeklyScheduledMinutesLimit),
    status: form.status,
    pic_employee_id: form.picEmployeeId || null,
    service_line: form.serviceLines[0] ?? form.serviceLine,
    service_lines: form.serviceLines,
    contract_reference: form.contractReference.trim() || null,
    contract_start_date: form.contractStartDate || null,
    contract_end_date: form.contractEndDate || null,
  };
}

function buildUpdatePayload(form: FormValues, row: SiteRow) {
  const payload: Record<string, unknown> = {};
  const officeFields: Array<[string, unknown, unknown]> = [
    ["site_name", form.locationName.trim(), row.site_name],
    ["region", form.region.trim() || null, row.region],
    ["address", form.address.trim() || null, row.address],
    ["latitude", Number(form.latitude), row.latitude],
    ["longitude", Number(form.longitude), row.longitude],
    ["geofence_radius", Number(form.geofence), row.geofence_radius],
    ["geofence_override_enabled", form.geofenceOverrideEnabled, row.geofence_override_enabled],
    ["timezone", form.timezone, row.timezone],
    ["weekly_scheduled_minutes_limit", Number(form.weeklyScheduledMinutesLimit), row.weekly_scheduled_minutes_limit],
    ["status", form.status, row.status === "inactive" ? "inactive" : "active"],
    ["pic_employee_id", form.picEmployeeId || null, row.pic_employee_id],
  ];
  for (const [key, value, current] of officeFields) {
    if (value !== current) payload[key] = value;
  }
  const code = form.code.trim().toUpperCase();
  if (code && code !== row.code) payload.code = code;

  const contractChanged =
    form.clientName.trim() !== (row.client_name ?? "")
    || form.serviceLine !== (row.service_line ?? "security")
    || form.serviceLines.join(",") !== (row.service_lines ?? []).join(",")
    || form.contractReference.trim() !== (row.contract_reference ?? "")
    || form.contractStartDate !== (row.contract_start_date ?? "")
    || form.contractEndDate !== (row.contract_end_date ?? "")
    || form.contractActive !== row.contract_active;
  if (contractChanged) {
    payload.client_name = form.clientName.trim() || null;
    payload.service_line = form.serviceLines[0] ?? form.serviceLine;
    payload.service_lines = form.serviceLines;
    payload.contract_reference = form.contractReference.trim() || null;
    payload.contract_start_date = form.contractStartDate || null;
    payload.contract_end_date = form.contractEndDate || null;
    payload.contract_active = form.contractActive;
  }
  return payload;
}

function initials(name: string | null): string {
  if (!name) return "—";
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");
}

export default function OfficesPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { session } = useSession();
  const roles = session?.permissions?.roles ?? [];
  const canManage = roles.some((role) => MANAGER_ROLES.includes(role));

  const [search, setSearch] = useState("");
  const [region, setRegion] = useState("");
  const options = useOptions();
  const [contractOverride, setContractStatus] = useState<"" | ContractStatus>();
  const contractStatus = contractOverride ?? options?.contract ?? "";
  const [allSites, setAllSites] = useState(false);
  const office = allSites ? undefined : options?.office_id;
  const {page,setPage,size,setSize} = useListPage(PAGE_SIZE);
  const [sort, setSort] = useState("site_name");

  const [dialog, setDialog] = useState<DialogState>(null);

  const listQuery = useQuery({
    queryKey: ["site-clients", session?.permissions, { page, size, sort, office, search: search.trim(), region, contractStatus }],
    queryFn: () => {
      const params: Record<string, unknown> = { page, page_size: size };
      if (sort !== "site_name") params.sort = sort;
      if (office) params.office_id = office;
      if (search.trim()) params.search = search.trim();
      if (region) params.region = region;
      if (contractStatus) params.contract_status = contractStatus;
      return api.get<SiteClientList>(endpoints.siteClients.list, { params });
    },
  });

  const employeesQuery = useQuery({
    queryKey: ["employees", "pic-options"],
    queryFn: () => api.get<Paginated<Employee>>(endpoints.employees.list, { params: { page_size: 100 } }),
    enabled: dialog !== null && canManage,
  });

  const saveMutation = useMutation({
    mutationFn: (input: { mode: "create"; payload: ReturnType<typeof buildCreatePayload> } | { mode: "edit"; id: string; payload: Record<string, unknown> }) =>
      input.mode === "create"
        ? api.post<SiteRow>(endpoints.siteClients.create, input.payload)
        : api.patch<SiteRow>(endpoints.siteClients.update(input.id), input.payload),
    onSuccess: (_row, input) => {
      queryClient.invalidateQueries({ queryKey: ["site-clients"] });
      queryClient.invalidateQueries({ queryKey: ["driver-monitor"] });
      toast({
        title: input.mode === "create" ? "Lokasi operasional ditambahkan" : "Lokasi operasional diperbarui",
        variant: "success",
      });
      setDialog(null);
    },
    onError: (error) =>
      toast({ title: "Gagal menyimpan lokasi operasional", description: (error as Error).message, variant: "error" }),
  });

  const denied = listQuery.error instanceof ApiError && [401, 403].includes(listQuery.error.status);
  const data = denied ? undefined : listQuery.data;
  const rangeStart = data && data.total > 0 ? (data.page - 1) * data.page_size + 1 : 0;
  const rangeEnd = data ? Math.min(data.page * data.page_size, data.total) : 0;

  function resetPage() {
    setPage(1);
  }

  function clearFilters() {
    setSort("site_name");
    setAllSites(true);
    setSearch("");
    setRegion("");
    setContractStatus("");
    setPage(1);
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Lokasi operasional"
        description="Kelola lokasi operasional, klien, kontrak layanan, radius geofence, dan penempatan tim."
      />

      {listQuery.isError ? (
        <Alert variant="destructive">
          <p className="font-medium">{denied ? "Akses lokasi ditolak." : data ? "Data lokasi tertinggal. Pembaruan gagal." : "Data lokasi operasional belum bisa dimuat."}</p>
          <p className="mt-1 text-muted-foreground">{(listQuery.error as Error).message}</p>
          <Button variant="outline" onClick={() => void listQuery.refetch()}>Coba lagi</Button>
        </Alert>
      ) : null}

      <section aria-label="Ringkasan lokasi operasional dan klien" className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
        {data ? (
          <>
            <KpiCard
              label="Total Klien Aktif"
              value={data.kpis.active_client_count}
              hint="Kontrak berjalan"
              icon={Handshake}
              tone="bg-blue-600 text-white"
            />
            <KpiCard
              label="Total Lokasi Terkelola"
              value={data.kpis.site_count}
              hint="Lokasi operasional terdaftar"
              icon={Building2}
              tone="bg-[#15803D] text-white"
            />
            <KpiCard
              label="Personel Ditempatkan"
              value={data.kpis.personnel_count.toLocaleString("id-ID")}
              hint={`${data.kpis.attendance_rate}% hadir hari ini`}
              icon={Users}
              tone="bg-[#6D28D9] text-white"
              hintTone="text-[#15803D]"
            />
            <KpiCard
              label="Perlu Perpanjangan"
              value={data.kpis.expiring_contract_count}
              hint="Dalam 30 hari ke depan"
              icon={CalendarClock}
              tone="bg-[#B45309] text-white"
              hintTone="text-[#B45309]"
            />
          </>
        ) : (
          listQuery.isPending && Array.from({ length: 4 }, (_, index) => (
            <Card key={index} className="h-24 animate-pulse border-slate-200 bg-slate-50 shadow-sm" />
          ))
        )}
      </section>

      <section aria-label="Daftar lokasi operasional dan klien">
        <Card className="flex flex-col gap-5 border-slate-200 p-5 shadow-sm">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
              <div className="relative w-full max-w-md">
                <Search
                  aria-hidden="true"
                  className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500"
                />
                <Input
                  type="search"
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value);
                    resetPage();
                  }}
                  placeholder="Cari nama lokasi, klien, atau kode..."
                  aria-label="Cari lokasi operasional atau klien"
                  className="pl-9"
                />
              </div>
              <Select
                aria-label="Filter wilayah"
                value={region}
                onChange={(event) => {
                  setRegion(event.target.value);
                  resetPage();
                }}
                className="w-full sm:w-auto"
              >
                <option value="">Semua Wilayah</option>
                {(data?.regions ?? []).map((option) => (
                  <option key={option} value={option}>{option}</option>
                ))}
              </Select>
              <Select
                aria-label="Filter status kontrak"
                value={contractStatus}
                onChange={(event) => {
                  setContractStatus(event.target.value as "" | ContractStatus);
                  resetPage();
                }}
                className="w-full sm:w-auto"
              >
                <option value="">Semua Status Kontrak</option>
                <option value="aktif">Aktif</option>
                <option value="perpanjangan">Perpanjangan</option>
                <option value="tanpa_kontrak">Tanpa kontrak</option>
              </Select>
            </div>
            {canManage ? (
              <Button onClick={() => setDialog({ mode: "create" })} className="shrink-0">
                <Plus aria-hidden="true" />
                Tambah Lokasi / Klien
              </Button>
            ) : null}
          </div>

          <ListControls size={size} sort={sort} reset={clearFilters}
            choices={{site_name:"Nama A–Z","-site_name":"Nama Z–A","-personnel_count":"Personel terbanyak"}}
            onSort={value => { setSort(value); resetPage(); }}
            onSize={value => { setSize(value); resetPage(); }}>
            {office && <span>Lokasi pilihan</span>}
          </ListControls>
          {listQuery.isError && !data ? null : listQuery.isPending ? (
            <LoadingBlock label="Memuat lokasi operasional…" />
          ) : data && data.items.length ? (
            <div role="region" aria-label="Tabel lokasi" tabIndex={0} className="max-h-[65vh] w-full overflow-auto">
              <table className="w-full border-collapse text-left">
                <caption className="sr-only">Daftar lokasi operasional dan klien</caption>
                <thead className="sticky top-0 z-10 bg-slate-50">
                  <tr className="border-b border-slate-200 text-xs text-slate-500">
                    <th scope="col" className="py-3 pr-2 font-medium">Lokasi operasional &amp; Klien</th>
                    <th scope="col" className="px-2 py-3 font-medium">Jenis Layanan</th>
                    <th scope="col" className="px-2 py-3 font-medium">PIC / Supervisor</th>
                    <th scope="col" className="px-2 py-3 text-right font-medium">Personel</th>
                    <th scope="col" className="px-2 py-3 text-center font-medium">Kehadiran</th>
                    <th scope="col" className="px-2 py-3 text-right font-medium">Geofence</th>
                    <th scope="col" className="px-2 py-3 font-medium">Status Lokasi</th>
                    <th scope="col" className="px-2 py-3 font-medium">Status Kontrak</th>
                    {canManage ? <th scope="col" className="py-3 pl-2 text-right font-medium">Aksi</th> : null}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200/70">
                  {data.items.map((row) => (
                    <tr key={row.id} className="hover:bg-slate-50/70">
                      <td className="py-3.5 pr-2">
                        <div className="flex items-center gap-3">
                          <span
                            aria-hidden="true"
                            className="flex size-9 shrink-0 items-center justify-center rounded-md bg-slate-100 text-blue-700"
                          >
                            <Building2 className="size-5" />
                          </span>
                          <div className="min-w-0">
                            <p className="whitespace-nowrap text-sm font-medium text-slate-900">
                              {row.site_name} <span className="font-mono text-xs text-slate-500">{row.code}</span>
                            </p>
                            <p className="whitespace-nowrap text-xs text-slate-500">
                              {row.client_name ?? "Belum ada kontrak klien"}{!options?.hide_region && <> · {row.region ?? "Wilayah belum diisi"}</>}
                            </p>
                          </div>
                        </div>
                      </td>
                      <td className="px-2 py-3.5">
                        {(row.service_lines ?? []).length ? (
                          <div className="flex flex-wrap gap-1">
                            {(row.service_lines ?? []).map((line) => (
                              <Badge key={line} variant="info">
                                {SERVICE_LINES.find((option) => option.value === line)?.label ?? line}
                              </Badge>
                            ))}
                          </div>
                        ) : (
                          <span className="text-xs text-slate-500">—</span>
                        )}
                      </td>
                      <td className="px-2 py-3.5">
                        {row.pic_name ? (
                          <div className="flex items-center gap-2">
                            <span
                              aria-hidden="true"
                              className="flex size-7 shrink-0 items-center justify-center rounded-full bg-[#E7EAFF] text-[11px] font-semibold text-[#155EEF]"
                            >
                              {initials(row.pic_name)}
                            </span>
                            <span className="whitespace-nowrap text-sm text-slate-800">{row.pic_name}</span>
                          </div>
                        ) : (
                          <span className="text-sm text-slate-500">Belum ditentukan</span>
                        )}
                      </td>
                      <td className="px-2 py-3.5 text-right text-sm tabular-nums text-slate-800">
                        {row.personnel_count}
                      </td>
                      <td className="px-2 py-3.5 text-center">
                        {row.personnel_count ? (
                          <Badge variant={row.attendance_rate >= 90 ? "success" : "warning"} className="tabular-nums">
                            {row.attendance_rate}%
                          </Badge>
                        ) : (
                          <span className="text-sm text-slate-500">—</span>
                        )}
                      </td>
                      <td className="px-2 py-3.5 text-right font-mono text-xs tabular-nums text-slate-500">
                        {row.geofence_radius} m
                      </td>
                      <td className="px-2 py-3.5">
                        <Badge variant={row.status === "active" ? "success" : "secondary"}>
                          {row.status === "active" ? "Aktif" : "Nonaktif"}
                        </Badge>
                      </td>
                      <td className="px-2 py-3.5">
                        <Badge variant={CONTRACT_VARIANTS[row.contract_status]}>
                          {CONTRACT_LABELS[row.contract_status]}
                        </Badge>
                      </td>
                      {canManage ? (
                        <td className="py-3.5 pl-2 text-right">
                          <div className="flex items-center justify-end gap-1">
                            {roles.some(role => role === "super_admin" || role === "hr_admin") && <><ContractTerms office={row.id} name={row.site_name} /><PortalPic office={row.id} scope={row.site_name} /></>}
                            <MapPreviewAction
                              name={row.site_name}
                              latitude={Number(row.latitude)}
                              longitude={Number(row.longitude)}
                            />
                            <Button
                              variant="outline"
                              size="icon"
                              className="size-8"
                              aria-label={`Edit ${row.site_name}`}
                              disabled={listQuery.isError} onClick={() => { saveMutation.reset(); setDialog({ mode: "edit", row }); }}
                            >
                              <Pencil aria-hidden="true" />
                            </Button>
                          </div>
                        </td>
                      ) : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState
              kind={office || search || region || contractStatus ? "filtered" : "no_data"}
              title={office || search || region || contractStatus ? "Tidak ada lokasi atau klien yang cocok" : "Belum ada lokasi operasional"}
              description={
                office || search || region || contractStatus
                  ? "Coba ubah kata kunci, wilayah, atau status kontrak."
                  : "Tambahkan lokasi operasional beserta klien dan kontraknya untuk mulai memantau penempatan."
              }
              action={
                office || search || region || contractStatus ? (
                  <Button variant="outline" size="sm" onClick={clearFilters}>
                    Hapus filter
                  </Button>
                ) : undefined
              }
            />
          )}

          {data ? (
            <footer className="flex flex-col gap-4 border-t border-slate-200/70 pt-4 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-slate-500">
                {data.total
                  ? `Menampilkan ${rangeStart}–${rangeEnd} dari ${data.total} lokasi`
                  : "Tidak ada data untuk ditampilkan"}
              </p>
              <div className="flex items-center gap-1">
                <Button
                  variant="outline"
                  size="icon"
                  className="size-8"
                  disabled={data.page <= 1}
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                  aria-label="Halaman sebelumnya"
                >
                  <ChevronLeft aria-hidden="true" />
                </Button>
                <span className="px-2 text-xs tabular-nums text-slate-600">
                  Halaman {data.page} dari {Math.max(1, data.pages)}
                </span>
                <Button
                  variant="outline"
                  size="icon"
                  className="size-8"
                  disabled={data.page >= data.pages}
                  onClick={() => setPage((current) => current + 1)}
                  aria-label="Halaman berikutnya"
                >
                  <ChevronRight aria-hidden="true" />
                </Button>
              </div>
            </footer>
          ) : null}
        </Card>
      </section>

      <Dialog open={dialog !== null} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent className="max-w-2xl">
          {dialog ? (
            <OfficesForm
              key={dialog.mode === "edit" ? dialog.row.id : "create"}
              dialog={dialog}
              employees={employeesQuery.data?.items ?? []}
              employeesLoading={employeesQuery.isPending}
              isSaving={saveMutation.isPending}
              errorMessage={employeesQuery.isError ? "Daftar PIC gagal dimuat." : saveMutation.isError ? (saveMutation.error as Error).message : null}
              onCancel={() => setDialog(null)}
              onSubmit={(form) => {
                if (dialog.mode === "create") {
                  saveMutation.mutate({ mode: "create", payload: buildCreatePayload(form) });
                } else {
                  saveMutation.mutate({
                    mode: "edit",
                    id: dialog.row.id,
                    payload: { ...buildUpdatePayload(form, dialog.row), expected_version: dialog.row.version },
                  });
                }
              }}
            />
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function KpiCard({
  label,
  value,
  hint,
  icon: Icon,
  tone,
  hintTone = "text-slate-500",
}: {
  label: string;
  value: number | string;
  hint: string;
  icon: LucideIcon;
  tone: string;
  hintTone?: string;
}) {
  return (
    <Card className="h-full border-slate-200 p-4 shadow-sm">
      <div className="flex items-start gap-3">
        <span aria-hidden="true" className={cn("flex size-10 shrink-0 items-center justify-center rounded-full", tone)}>
          <Icon className="size-5" />
        </span>
        <div className="min-w-0">
          <p className="text-xs text-slate-500">{label}</p>
          <p className="text-2xl font-semibold tabular-nums text-slate-900">{value}</p>
          <p className={cn("text-xs", hintTone)}>{hint}</p>
        </div>
      </div>
    </Card>
  );
}

function OfficesForm({
  dialog,
  employees,
  employeesLoading,
  isSaving,
  errorMessage,
  onCancel,
  onSubmit,
}: {
  dialog: NonNullable<DialogState>;
  employees: Employee[];
  employeesLoading: boolean;
  isSaving: boolean;
  errorMessage: string | null;
  onCancel: () => void;
  onSubmit: (form: FormValues) => void;
}) {
  const isEdit = dialog.mode === "edit";
  const [form, setForm] = useState<FormValues>(() => (dialog.mode === "edit" ? formFromRow(dialog.row) : EMPTY_FORM));

  function update<K extends keyof FormValues>(key: K, value: FormValues[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit(form);
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>{isEdit ? "Ubah Lokasi operasional" : "Tambah Lokasi operasional"}</DialogTitle>
        <DialogDescription>
          {isEdit
            ? "Perbarui data lokasi operasional, PIC, konfigurasi geofence, dan kontrak klien. Status kontrak dihitung otomatis oleh sistem."
            : "Buat lokasi operasional. Isi data klien & kontrak untuk kontrak aktif, atau kosongkan untuk tanpa kontrak."}
        </DialogDescription>
      </DialogHeader>
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1">
            <label htmlFor="site-name" className="text-sm font-medium">Nama Lokasi</label>
            <Input
              id="site-name"
              required
              maxLength={150}
              value={form.locationName}
              onChange={(event) => update("locationName", event.target.value)}
              placeholder="Contoh: Menara Thamrin"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-code" className="text-sm font-medium">Kode Lokasi</label>
            <Input
              id="site-code"
              maxLength={50}
              value={form.code}
              onChange={(event) => update("code", event.target.value)}
              placeholder="Otomatis jika dikosongkan"
            />
            <p className="text-xs text-muted-foreground">Huruf besar, angka, tanda hubung, atau garis bawah; harus unik.</p>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-client" className="text-sm font-medium">Nama Perusahaan Klien</label>
            <Input
              id="site-client"
              maxLength={150}
              value={form.clientName}
              onChange={(event) => update("clientName", event.target.value)}
              placeholder="Kosongkan jika tanpa kontrak"
            />
            {!isEdit ? <p className="text-xs text-muted-foreground">Kosongkan untuk membuat lokasi tanpa kontrak.</p> : null}
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-region" className="text-sm font-medium">Wilayah</label>
            <Input
              id="site-region"
              maxLength={50}
              value={form.region}
              onChange={(event) => update("region", event.target.value)}
              placeholder="Contoh: Jakarta"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-pic" className="text-sm font-medium">PIC / Supervisor</label>
            <Select
              id="site-pic"
              value={form.picEmployeeId}
              onChange={(event) => update("picEmployeeId", event.target.value)}
              disabled={employeesLoading}
            >
              <option value="">Belum ditentukan</option>
              {employees.map((employee) => (
                <option key={employee.id} value={employee.id}>
                  {employee.full_name} ({employee.employee_number})
                </option>
              ))}
            </Select>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-timezone" className="text-sm font-medium">Zona Waktu</label>
            <Select
              id="site-timezone"
              value={form.timezone}
              onChange={(event) => update("timezone", event.target.value)}
            >
              {TIMEZONES.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </Select>
          </div>
          <div className="flex flex-col gap-1 sm:col-span-2">
            <label htmlFor="site-address" className="text-sm font-medium">Alamat</label>
            <Input
              id="site-address"
              maxLength={2000}
              value={form.address}
              onChange={(event) => update("address", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-latitude" className="text-sm font-medium">Latitude</label>
            <Input
              id="site-latitude"
              type="number"
              step="any"
              required
              min={-90}
              max={90}
              value={form.latitude}
              onChange={(event) => update("latitude", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-longitude" className="text-sm font-medium">Longitude</label>
            <Input
              id="site-longitude"
              type="number"
              step="any"
              required
              min={-180}
              max={180}
              value={form.longitude}
              onChange={(event) => update("longitude", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-geofence" className="text-sm font-medium">Radius Geofence (m)</label>
            <Input
              id="site-geofence"
              type="number"
              min={25}
              max={500}
              required
              value={form.geofence}
              onChange={(event) => update("geofence", event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-weekly-limit" className="text-sm font-medium">Batas jadwal mingguan (menit)</label>
            <Input
              id="site-weekly-limit"
              type="number"
              min={0}
              max={10080}
              value={form.weeklyScheduledMinutesLimit}
              onChange={(event) => update("weeklyScheduledMinutesLimit", event.target.value)}
            />
            <p className="text-xs text-muted-foreground">Contoh 2.400 menit untuk 40 jam. Isi 0 jika tidak ada batas.</p>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="site-status" className="text-sm font-medium">Status Lokasi</label>
            <Select
              id="site-status"
              value={form.status}
              onChange={(event) => update("status", event.target.value as "active" | "inactive")}
            >
              <option value="active">Aktif</option>
              <option value="inactive">Nonaktif</option>
            </Select>
            <p className="text-xs text-muted-foreground">Tidak mengubah status kontrak klien.</p>
          </div>
          <div className="flex items-end pb-2">
            <label className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={form.geofenceOverrideEnabled}
                onChange={(event) => update("geofenceOverrideEnabled", event.target.checked)}
                aria-label="Izinkan override geofence"
              />
              Izinkan override geofence
            </label>
          </div>
          <div className="col-span-full flex flex-col gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-semibold text-slate-900">Kontrak klien</p>
              {isEdit ? (
                <Badge variant={CONTRACT_VARIANTS[dialog.row.contract_status]}>
                  Status kontrak saat ini: {CONTRACT_LABELS[dialog.row.contract_status]}
                </Badge>
              ) : null}
            </div>
            <p className="text-xs text-muted-foreground">
              Status kontrak (Aktif / Perpanjangan / Tanpa kontrak) dihitung dari tanggal mulai dan akhir kontrak menurut zona waktu lokasi.
              Untuk mengubahnya, perbarui data kontrak di bawah atau nonaktifkan kontrak.
            </p>
            {isEdit ? (
              <div className="flex flex-col gap-1">
                <label htmlFor="site-contract-active" className="text-sm font-medium">Aktivasi kontrak</label>
                <Select
                  id="site-contract-active"
                  value={form.contractActive ? "active" : "inactive"}
                  onChange={(event) => update("contractActive", event.target.value === "active")}
                >
                  <option value="active">Aktif</option>
                  <option value="inactive">Nonaktif (tanpa kontrak)</option>
                </Select>
              </div>
            ) : null}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="flex flex-col gap-1">
                <span className="text-sm font-medium">Jenis Layanan (bisa lebih dari satu)</span>
                <div className="flex flex-wrap gap-4 rounded-md border border-slate-200 bg-white px-3 py-2" role="group" aria-label="Jenis layanan">
                  {SERVICE_LINES.map((option) => (
                    <label key={option.value} className="flex items-center gap-2 text-sm">
                      <Checkbox
                        checked={form.serviceLines.includes(option.value)}
                        onChange={(event) => {
                          const next = event.target.checked
                            ? [...form.serviceLines, option.value]
                            : form.serviceLines.filter((line) => line !== option.value);
                          update("serviceLines", next);
                          if (next[0]) update("serviceLine", next[0]);
                        }}
                        aria-label={`Layanan ${option.label}`}
                      />
                      {option.label}
                    </label>
                  ))}
                </div>
              </div>
              <div className="flex flex-col gap-1">
                <label htmlFor="site-contract-ref" className="text-sm font-medium">Nomor Kontrak</label>
                <Input
                  id="site-contract-ref"
                  maxLength={100}
                  value={form.contractReference}
                  onChange={(event) => update("contractReference", event.target.value)}
                />
              </div>
              <div className="flex flex-col gap-1">
                <label htmlFor="site-contract-start" className="text-sm font-medium">Mulai Kontrak</label>
                <Input
                  id="site-contract-start"
                  type="date"
                  value={form.contractStartDate}
                  onChange={(event) => update("contractStartDate", event.target.value)}
                />
              </div>
              <div className="flex flex-col gap-1">
                <label htmlFor="site-contract-end" className="text-sm font-medium">Berakhir Kontrak</label>
                <Input
                  id="site-contract-end"
                  type="date"
                  min={form.contractStartDate || undefined}
                  value={form.contractEndDate}
                  onChange={(event) => update("contractEndDate", event.target.value)}
                />
              </div>
            </div>
          </div>
        </div>

        {errorMessage ? (
          <Alert variant="destructive">
            <p className="text-sm">{errorMessage}</p>
          </Alert>
        ) : null}

        <DialogFooter>
          <Button type="button" variant="outline" onClick={onCancel}>
            Batal
          </Button>
          <Button type="submit" disabled={isSaving}>
            {isSaving ? "Menyimpan…" : "Simpan Lokasi"}
          </Button>
        </DialogFooter>
      </form>
    </>
  );
}
