"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BrushCleaning, CheckCircle2, Plus, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";

import { EmployeePicker, OfficePicker } from "@/components/shared/entity-pickers";
import { PageHeader } from "@/components/shared/page-header";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Alert, EmptyState } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { cn, formatNumber } from "@/lib/utils";
import { hasAnyRole } from "@/lib/auth/permissions";
import type {
  CleaningArea,
  CleaningAreaAssignment,
  CleaningChecklistItem,
  Employee,
  Office,
  Paginated,
  RosterAssignment,
} from "@/lib/api/types";

import { HrOversight, type BoardFocus } from "./hr-oversight";
import { CleaningShiftBoard } from "./shift-board";
import { formatWindow, localInput, resolveTimeZone, SITE_TIMES } from "@/lib/timezone";

const tableFrame = "overflow-x-auto rounded-lg border border-slate-200";
const tableHead = "border-b border-slate-200 bg-slate-100 text-xs font-semibold uppercase tracking-wide text-slate-600 [&>th]:px-4 [&>th]:py-3";
const tableRow = "hover:bg-slate-50 [&>td]:px-4 [&>td]:py-3";
const siteTones = ["bg-indigo-100 text-indigo-900", "bg-teal-100 text-teal-900", "bg-sky-100 text-sky-900", "bg-violet-100 text-violet-900"];

function employeeInitials(name?: string | null) {
  return name?.trim().split(/\s+/).slice(0, 2).map((word) => Array.from(word)[0]).join("").toLocaleUpperCase("id-ID") || "—";
}

const MANAGE_ROLES = [
  "super_admin",
  "hr_admin",
  "office_admin",
  "bujp_admin",
  "squad_leader",
  "korlap",
];

import { StandardManagement } from "./standard-management";
import { Inventory, AreaLabel } from "./inventory";
import { AreaTemplates } from "./area-templates";
import { WeekPatterns } from "./week-patterns";
import { CleaningSiteFilter } from "./site-filter";

type AreaForm = {
  office_id: string;
  code: string;
  name: string;
  floor_label: string;
  workers_required: number;
  inspection_required: boolean;
  instruction: string;
  is_priority: boolean;
  items: CleaningChecklistItem[];
};

type AssignmentForm = {
  cleaning_area_id: string;
  roster_assignment_id: string;
  planned_start: string;
  planned_end: string;
  sequence: string;
  supervisor_employee_id: string;
  instruction_override: string;
};

const EMPTY_AREA: AreaForm = {
  office_id: "",
  code: "",
  name: "",
  floor_label: "",
  workers_required: 1,
  inspection_required: false,
  instruction: "",
  is_priority: false,
  items: [{ code: "", label: "", required: true }],
};

const EMPTY_ASSIGNMENT: AssignmentForm = {
  cleaning_area_id: "",
  roster_assignment_id: "",
  planned_start: "",
  planned_end: "",
  sequence: "0",
  supervisor_employee_id: "",
  instruction_override: "",
};

export default function CleaningAreasPage() {
  const { session } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const canManage = hasAnyRole(session?.permissions, MANAGE_ROLES);

  const [officeId, setOfficeId] = useState("");
  const [client, setClient] = useState("");
  const [floor, setFloor] = useState("");
  const [areaSearch, setAreaSearch] = useState("");
  const [dutyDate, setDutyDate] = useState("");
  const canPlan = hasAnyRole(session?.permissions, ["super_admin", "hr_admin", "office_admin", "supervisor"]);
  const canReviewPolicy = hasAnyRole(session?.permissions, ["super_admin", "hr_admin"]);
  const [standardOffice, setStandardOffice] = useState("");
  const [focus, setFocus] = useState<BoardFocus | null>(null);
  const [tab, setTab] = useState<string | null>(null);
  const currentTab = tab ?? (!canManage && canPlan ? "assignments" : "areas");
  const [detail, setDetail] = useState<CleaningArea | null>(null);
  const [tool, setTool] = useState<"Template Area" | "Standar & Versi" | "Pola Mingguan" | null>(null);
  const [editingArea, setEditingArea] = useState<CleaningArea | null>(null);
  const [areaDialogOpen, setAreaDialogOpen] = useState(false);
  const [areaForm, setAreaForm] = useState<AreaForm>(EMPTY_AREA);
  const [assignmentDialogOpen, setAssignmentDialogOpen] = useState(false);
  const [assignmentForm, setAssignmentForm] = useState<AssignmentForm>(EMPTY_ASSIGNMENT);
  const [formError, setFormError] = useState<string | null>(null);

  const officesQuery = useQuery({
    queryKey: ["cleaning", "offices"],
    queryFn: () => api.get<{ items: Office[] }>(endpoints.offices.list, { params: { page: 1, page_size: 100 } }),
  });
  const areasQuery = useQuery({
    enabled: !client.trim() || Boolean(officeId),
    queryKey: ["cleaning", "areas", officeId, canManage],
    queryFn: () => api.get<CleaningArea[]>(endpoints.cleaning.areas, {
      params: { office_id: officeId || undefined, include_inactive: canManage },
    }),
  });
  const assignmentsQuery = useQuery({
    enabled: !canPlan && (!client.trim() || Boolean(officeId)),
    queryKey: ["cleaning", "area-assignments", officeId, dutyDate],
    queryFn: () => api.get<CleaningAreaAssignment[]>(endpoints.cleaning.areaAssignments, {
      params: { office_id: officeId || undefined, duty_date: dutyDate || undefined },
    }),
  });
  const selectedArea = areasQuery.data?.find((area) => area.id === assignmentForm.cleaning_area_id);
  const assignmentOfficeId = selectedArea?.office_id ?? "";
  const officeTimezone = (id: string) => {
    const timezone = officesQuery.data?.items.find((office) => office.id === id)?.timezone;
    return resolveTimeZone(timezone);
  };
  const assignmentTimezone = officeTimezone(assignmentOfficeId);
  const siteTime = SITE_TIMES[assignmentTimezone];
  const rosterQuery = useQuery({
    queryKey: ["cleaning", "roster-assignments", assignmentOfficeId, dutyDate],
    queryFn: () => api.get<RosterAssignment[]>(endpoints.roster.assignments, {
      params: { office_id: assignmentOfficeId, duty_date: dutyDate || undefined },
    }),
    enabled: assignmentDialogOpen && Boolean(assignmentOfficeId),
  });
  const cleaningEmployeesQuery = useQuery({
    queryKey: ["cleaning", "employees", assignmentOfficeId],
    queryFn: () => api.get<Paginated<Employee>>(endpoints.employees.list, {
      params: { page_size: 100, service_line: "cleaning", office_id: assignmentOfficeId },
    }),
    enabled: assignmentDialogOpen && Boolean(assignmentOfficeId),
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["cleaning", "areas"] });
    void queryClient.invalidateQueries({ queryKey: ["cleaning", "shift-board"] });
    void queryClient.invalidateQueries({ queryKey: ["cleaning", "area-assignments"] });
  };
  const toggleArea = useMutation({
    mutationFn: (area: CleaningArea) => api.patch(endpoints.cleaning.areas + "/" + area.id, {
      ...area, expected_checklist_version: area.checklist_version, status: area.status === "active" ? "inactive" : "active",
    }),
    onSuccess: invalidate,
    onError: (error: Error) => toast({ title: "Status area gagal diubah", description: error.message, variant: "error" }),
  });
  const createArea = useMutation({
    mutationFn: (payload: {
      office_id: string;
      code: string;
      name: string;
      floor_label: string | null;
      instruction: string | null;
      checklist_items: CleaningChecklistItem[];
      is_priority: boolean;
      parent_area_id?: string | null; is_floor?: boolean; workers_required?: number; inspection_required?: boolean;
    }) => editingArea
      ? api.patch<CleaningArea>(`${endpoints.cleaning.areas}/${editingArea.id}`, {
        ...payload, expected_checklist_version: editingArea.checklist_version,
      })
      : api.post<CleaningArea>(endpoints.cleaning.areas, payload),
    onSuccess: () => {
      invalidate();
      setAreaDialogOpen(false);
      setEditingArea(null);
      setAreaForm(EMPTY_AREA);
      setFormError(null);
      toast({ title: "Area tersimpan", description: "Checklist yang diterbitkan berlaku untuk penugasan baru.", variant: "success" });
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const createAssignment = useMutation({
    mutationFn: (payload: {
      cleaning_area_id: string;
      roster_assignment_id: string;
      planned_start: string;
      planned_end: string;
      sequence: number;
      supervisor_employee_id: string | null;
      instruction_override: string | null;
    }) => api.post<CleaningAreaAssignment>(endpoints.cleaning.areaAssignments, payload),
    onSuccess: () => {
      invalidate();
      setAssignmentDialogOpen(false);
      setAssignmentForm(EMPTY_ASSIGNMENT);
      setFormError(null);
      toast({ title: "Penugasan tersimpan", description: "Area sudah dihubungkan ke roster shift Cleaning.", variant: "success" });
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const officeName = (id: string) =>
    officesQuery.data?.items.find((item) => item.id === id)?.name ?? id;
  const siteTone = (id: string) => {
    const index = (officesQuery.data?.items ?? []).findIndex((item) => item.id === id);
    return siteTones[Math.max(index, 0) % siteTones.length];
  };
  const activeAssignments = assignmentsQuery.data?.filter((assignment) => assignment.status === "active").length;
  const areaName = (id: string) =>
    areasQuery.data?.find((item) => item.id === id)?.name ?? id;
  const rosterAssignments = (rosterQuery.data ?? []).filter(
    (item) => item.office_id === assignmentOfficeId && item.service_line === "cleaning"
      && (!dutyDate || item.duty_date === dutyDate) && ["assigned", "checked_in"].includes(item.status),
  );
  const cleaningEmployeeNames = useMemo(
    () => new Map((cleaningEmployeesQuery.data?.items ?? []).map((item) => [item.id, item.full_name])),
    [cleaningEmployeesQuery.data],
  );

  const selectedRoster = rosterAssignments.find((item) => item.id === assignmentForm.roster_assignment_id);
  const allAreas = areasQuery.data ?? [];
  const floorName = (area: CleaningArea) => allAreas.find(row => row.id === area.parent_area_id)?.name || area.floor_label || "";
  const floorOptions = (rows: CleaningArea[]) => Array.from(new Set(rows.map(row => row.is_floor ? row.name : floorName(row)).filter(Boolean))).sort();
  const floors = floorOptions(allAreas);
  const otherSite = useQuery({
    queryKey: ["cleaning", "areas", areaForm.office_id, false],
    enabled: areaDialogOpen && !!areaForm.office_id && !!officeId && areaForm.office_id !== officeId,
    queryFn: () => api.get<CleaningArea[]>(endpoints.cleaning.areas, { params: {office_id: areaForm.office_id} }),
  });
  const formAreas = officeId && areaForm.office_id !== officeId ? otherSite.data ?? [] :
    allAreas.filter(row => row.office_id === areaForm.office_id);
  const formFloors = floorOptions(formAreas);
  const visibleAreas = allAreas.filter((area) => {
    const query = areaSearch.trim().toLocaleLowerCase("id");
    return !area.is_floor && (!floor || floorName(area) === floor) && [area.name, area.code, floorName(area), officeName(area.office_id)]
      .some((value) => value.toLocaleLowerCase("id").includes(query));
  });

  function selectRoster(id: string) {
    const roster = rosterAssignments.find((item) => item.id === id);
    setFormError(null);
    setAssignmentForm((current) => ({
      ...current, roster_assignment_id: id,
      planned_start: roster ? localInput(roster.planned_start, assignmentTimezone) : "",
      planned_end: roster ? localInput(roster.planned_end, assignmentTimezone) : "",
    }));
  }

  function openAreaDialog() {
    setEditingArea(null);
    setFormError(null);
    setAreaForm({ ...EMPTY_AREA, office_id: officeId, items: [{ code: "", label: "", required: true }] });
    setAreaDialogOpen(true);
  }

  function editArea(area: CleaningArea, duplicate = false) {
    setEditingArea(duplicate ? null : area);
    setFormError(null);
    setAreaForm({
      office_id: area.office_id, code: duplicate ? "" : area.code, name: area.name, floor_label: floorName(area),
      workers_required: area.workers_required ?? 1, inspection_required: area.inspection_required ?? false,
      instruction: area.instruction ?? "", is_priority: area.is_priority ?? false, items: area.checklist_items.map((item) => ({ ...item })),
    });
    setAreaDialogOpen(true);
  }

  function moveItem(index: number, delta: number) {
    setAreaForm((form) => {
      const items = [...form.items];
      const moved = items.splice(index, 1)[0];
      items.splice(index + delta, 0, moved);
      return { ...form, items };
    });
  }

  function openAssignmentDialog() {
    setFormError(null);
    setAssignmentForm({ ...EMPTY_ASSIGNMENT, cleaning_area_id: areasQuery.data?.find((area) => area.status === "active" && !area.is_floor && !area.parent_area_id && !area.inspection_required && (area.workers_required ?? 1) === 1)?.id ?? "" });
    setAssignmentDialogOpen(true);
  }

  function submitArea() {
    const code = areaForm.code || crypto.randomUUID();
    const name = areaForm.name.trim();
    if (!areaForm.office_id || !name) {
      setFormError("Lokasi dan nama area wajib diisi.");

      setFormError("Site, kode, dan nama area wajib diisi.");
      return;
    }
    const items = areaForm.items.filter(item => item.label.trim()).map(item => ({
      ...item, code: item.code || crypto.randomUUID(), label: item.label.trim(),
    }));
    if (!items.length) {
      setFormError("Tambahkan minimal satu tugas checklist.");
      return;

    }
    if (!Number.isInteger(areaForm.workers_required) || areaForm.workers_required < 1 || areaForm.workers_required > 20) {
      setFormError("Jumlah petugas harus antara 1 dan 20.");
      return;
    }
    const parent = formAreas.find(row => row.is_floor && row.name.toLowerCase() === areaForm.floor_label.trim().toLowerCase());

    createArea.mutate({
      office_id: areaForm.office_id,
      code,
      name,
      floor_label: areaForm.floor_label.trim() || null,
      instruction: areaForm.instruction.trim() || null,
      checklist_items: items,
      parent_area_id: parent?.id ?? null, is_floor: false,
      workers_required: areaForm.workers_required, inspection_required: areaForm.inspection_required,

      is_priority: areaForm.is_priority,
    });
  }

  function submitAssignment() {
    const { planned_start, planned_end } = assignmentForm;
    if (!selectedArea || !selectedRoster || !planned_start || !planned_end) {
      setFormError("Pilih area, petugas terjadwal, dan waktu penugasan.");
      return;
    }
    const start = new Date(planned_start === localInput(selectedRoster.planned_start, assignmentTimezone)
      ? selectedRoster.planned_start : planned_start + siteTime.offset);
    const end = new Date(planned_end === localInput(selectedRoster.planned_end, assignmentTimezone)
      ? selectedRoster.planned_end : planned_end + siteTime.offset);
    if (!Number.isFinite(start.getTime()) || !Number.isFinite(end.getTime()) || end <= start) {
      setFormError("Waktu selesai harus setelah waktu mulai.");
      return;
    }
    if (start < new Date(selectedRoster.planned_start) || end > new Date(selectedRoster.planned_end)) {
      setFormError("Waktu penugasan harus berada dalam jam shift petugas.");
      return;
    }
    createAssignment.mutate({
      cleaning_area_id: assignmentForm.cleaning_area_id,
      roster_assignment_id: assignmentForm.roster_assignment_id,
      planned_start: start.toISOString(),
      planned_end: end.toISOString(),
      sequence: Number(assignmentForm.sequence) || 0,
      supervisor_employee_id: assignmentForm.supervisor_employee_id || null,
      instruction_override: assignmentForm.instruction_override.trim() || null,
    });
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Kebersihan"
        description="Kelola checklist per area dan bagikan pekerjaan kepada petugas yang sudah terjadwal."
      />

      {!canManage && !canPlan ? (
        <EmptyState
          kind="forbidden"
          title="Akses pengelolaan terbatas"
          description="Hanya Super Admin, HR, Admin Lokasi, BKOJP, Komandan Regu, dan Korlap yang dapat mengelola area Cleaning."
        />
      ) : null}

      <Tabs value={currentTab} onValueChange={setTab} className="gap-5">
        <TabsList className="gap-2 border-slate-200 pb-2 [&>button]:rounded-lg [&>button]:border-0 [&>button]:px-4 [&>button[aria-selected=true]]:bg-indigo-100 [&>button[aria-selected=true]]:font-semibold [&>button[aria-selected=true]]:text-indigo-900">
          <TabsTrigger value="areas">Area</TabsTrigger>
          <TabsTrigger value="assignments">Penugasan</TabsTrigger>
          {canPlan && <TabsTrigger value="monitoring">Monitoring</TabsTrigger>}
        </TabsList>
        {canPlan && <TabsContent value="monitoring" className="space-y-5">
          <CleaningShiftBoard monitoring key={JSON.stringify(focus)} initialOffice={focus?.office ?? officeId} focus={focus} canApprove={canReviewPolicy} />
          {canReviewPolicy && <HrOversight openStandards={(office) => { setStandardOffice(office); setTab("areas"); setTool("Standar & Versi"); }} openBoard={(selection) => {
            setFocus(selection);
            window.scrollTo({ top: 0, behavior: "smooth" });
          }} />}
        </TabsContent>}

        <TabsContent value="areas" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CleaningSiteFilter client={client} setClient={setClient}
              site={officeId} setSite={(value) => { setOfficeId(value); setFloor(""); }} />
            <div className="flex flex-wrap gap-2">
              {canReviewPolicy && <Button variant="outline" onClick={() => setTool("Template Area")}>Template Area</Button>}
              {canPlan && <Button variant="outline" onClick={() => { setStandardOffice(""); setTool("Standar & Versi"); }}>Standar & Versi</Button>}
              {canManage && <Button className="bg-blue-700 hover:bg-blue-800" onClick={openAreaDialog}>
                <Plus aria-hidden="true" /> Tambah Area
              </Button>}
            </div>
          </div>
          {officeId && canManage && <Inventory key={officeId} office={officeId} scope={session?.permissions.user_id} />}
          <Card className="border-slate-200 bg-white shadow-sm">
            <CardContent className="p-5">
              <div className="mb-4 flex flex-wrap items-center gap-3">
                <Input aria-label="Cari area" placeholder="Cari nama, kode, lantai, atau lokasi"
                  value={areaSearch} onChange={(event) => setAreaSearch(event.target.value)} className="max-w-sm" />
                <Select aria-label="Filter lantai" className="max-w-56" value={floor} onChange={(event) => setFloor(event.target.value)}>
                  <option value="">Semua lantai</option>
                  {floors.map(name => <option key={name}>{name}</option>)}
                </Select>
                <span className="ml-auto text-sm text-muted-foreground">{visibleAreas.length} area</span>
              </div>
              {client.trim() && !officeId ? <p className="text-sm text-muted-foreground">Pilih site klien untuk melihat area dan checklist.</p> : areasQuery.isError ? (
                <Alert variant="destructive">Daftar area gagal dimuat. <Button variant="outline" size="sm" onClick={() => areasQuery.refetch()}>Coba lagi</Button></Alert>
              ) : areasQuery.isPending ? (
                <p className="py-8 text-center text-sm text-muted-foreground">Memuat area...</p>
              ) : visibleAreas.length ? (
                <div className={tableFrame}>
                  <table className="w-full min-w-[44rem] text-left text-sm">
                    <caption className="sr-only">Daftar area kebersihan</caption>
                    <thead>
                      <tr className={tableHead}>
                        <th scope="col">Area</th>
                        <th>Lantai</th><th>Checklist</th><th>Status</th><th>Aksi</th>

                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {visibleAreas.map((area) => (
                        <tr key={area.id} className={tableRow}>
                          <td className="py-3">
                            <button className="font-semibold text-blue-700 hover:underline" onClick={() => setDetail(area)}>{area.name}</button>
                            {canManage && area.status==="active" && !area.is_floor && <AreaLabel id={area.id} enabled={"qr_enabled" in area && area.qr_enabled === true}/> }
                            {area.is_priority && <Badge variant="warning">Prioritas</Badge>}
                            {!officeId && <p className="text-xs text-muted-foreground">{officeName(area.office_id)}</p>}
                          </td>
                          <td>{floorName(area) || "—"}</td>
                          <td>{area.checklist_items.length} tugas</td>
                          <td><Badge variant={area.status === "active" ? "success" : "secondary"}>{area.status === "active" ? "Aktif" : "Nonaktif"}</Badge></td>
                          <td>{canManage && <DropdownMenu>
                            <DropdownMenuTrigger asChild><Button variant="ghost" aria-label={`Aksi ${area.name}`}>⋮</Button></DropdownMenuTrigger>
                            <DropdownMenuContent>
                              <DropdownMenuItem onSelect={() => editArea(area)}>Edit Area</DropdownMenuItem>
                              <DropdownMenuItem onSelect={() => editArea(area, true)}>Duplikat Area</DropdownMenuItem>
                              <DropdownMenuItem disabled={toggleArea.isPending} onSelect={() => toggleArea.mutate(area)}>
                                {area.status === "active" ? "Nonaktifkan Area" : "Aktifkan Area"}
                              </DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>}</td>

                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState title={areaSearch.trim() ? "Area tidak ditemukan" : "Belum ada area"}
                  description={areaSearch.trim() ? "Coba kata kunci lain." : "Buat area kebersihan pertama untuk lokasi yang dipilih."} />
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="assignments" className="space-y-4">
          {canPlan && <>
            <Button variant="outline" onClick={() => setTool("Pola Mingguan")}>Pola Mingguan</Button>
            <CleaningShiftBoard initialOffice={officeId} focus={null} canApprove={canReviewPolicy} />
          </>}
          {!canPlan && <>
          <CleaningSiteFilter client={client} setClient={setClient} site={officeId} setSite={setOfficeId} />
          <Card className="border-slate-200 bg-white shadow-sm">
            <CardContent className="p-5">
              <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
                <div className="flex flex-wrap items-end gap-3">
                  <label className="grid gap-1 text-sm font-medium">
                    Tanggal tugas
                    <Input className="bg-slate-50" type="date" value={dutyDate} onChange={(event) => setDutyDate(event.target.value)} />
                  </label>
                  {(!client.trim() || officeId) && assignmentsQuery.isSuccess && activeAssignments != null && <Badge variant={activeAssignments ? "success" : "secondary"} className="mb-1 gap-1.5">
                    <CheckCircle2 aria-hidden="true" className="size-3.5" />{formatNumber(activeAssignments)} penugasan aktif
                  </Badge>}
                </div>
                <Button className="bg-blue-700 hover:bg-blue-800" onClick={openAssignmentDialog} disabled={!canManage || !areasQuery.data?.length}>
                  <Plus aria-hidden="true" /> Hubungkan ke Shift
                </Button>
              </div>
              {client.trim() && !officeId ? <p className="text-sm text-muted-foreground">Pilih site klien untuk melihat penugasan.</p> : assignmentsQuery.isError ? (
                <Alert variant="destructive">Penugasan gagal dimuat. <Button variant="outline" size="sm" onClick={() => assignmentsQuery.refetch()}>Coba lagi</Button></Alert>
              ) : assignmentsQuery.isPending ? (
                <p className="py-8 text-center text-sm text-muted-foreground">Memuat penugasan...</p>
              ) : assignmentsQuery.data?.length ? (
                <div className={tableFrame}>
                  <table className="w-full min-w-[44rem] text-left text-sm">
                    <caption className="sr-only">Daftar penugasan area kebersihan</caption>
                    <thead>
                      <tr className={tableHead}>
                        <th scope="col">Area</th>
                        <th scope="col">Karyawan</th>
                        <th scope="col">Site</th>
                        <th scope="col">Jadwal</th>
                        <th scope="col">Urutan</th>
                        <th scope="col">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {assignmentsQuery.data.map((assignment) => (
                        <tr key={assignment.id} className={tableRow}>
                          <td>
                            <div className="flex items-center gap-2.5 font-semibold">
                              <span className={cn("rounded-lg p-2", siteTone(assignment.office_id))}><BrushCleaning aria-hidden="true" className="size-4" /></span>
                              {areaName(assignment.cleaning_area_id)}
                            </div>
                          </td>
                          <td>
                            <div className="flex items-center gap-2.5">
                              <span aria-hidden="true" className="flex size-8 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-semibold text-indigo-900">{employeeInitials(assignment.employee_name)}</span>
                              <div>
                                <p className="font-semibold">{assignment.employee_name ?? "—"}</p>
                                {assignment.employee_number ? (
                                  <p className="font-mono text-xs text-muted-foreground">{assignment.employee_number}</p>
                                ) : null}
                                {assignment.supervisor_name ? (
                                  <p className="text-xs text-muted-foreground">Spv: {assignment.supervisor_name}</p>
                                ) : null}
                              </div>
                            </div>
                          </td>
                          <td><Badge className={siteTone(assignment.office_id)}>{officeName(assignment.office_id)}</Badge></td>
                          <td className="whitespace-nowrap text-xs tabular-nums">
                            {formatWindow(assignment.planned_start, assignment.planned_end, officeTimezone(assignment.office_id))}
                          </td>
                          <td><Badge variant="secondary" className="rounded-md tabular-nums">{assignment.sequence}</Badge></td>
                          <td className="py-3"><Badge variant={assignment.status === "active" ? "success" : "secondary"}>{assignment.status === "active" ? "Aktif" : "Nonaktif"}</Badge></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState title="Belum ada penugasan area" description="Hubungkan area ke roster shift Cleaning yang aktif." />
              )}
            </CardContent>
          </Card>
          </>}
        </TabsContent>
      </Tabs>
      <Dialog open={!!tool} onOpenChange={() => setTool(null)}>
        <DialogContent className="max-w-6xl">
          <DialogTitle>{tool}</DialogTitle>
          <DialogDescription>Kelola konfigurasi untuk lokasi yang dipilih.</DialogDescription>
          {canPlan && tool === "Pola Mingguan" && <WeekPatterns initialOffice={officeId} />}
          {canPlan && tool === "Standar & Versi" && <StandardManagement initialOffice={standardOffice || officeId} canPublish={canReviewPolicy} />}
          {canReviewPolicy && tool === "Template Area" && <AreaTemplates initialOffice={officeId} />}
        </DialogContent>
      </Dialog>
      <Dialog open={!!detail} onOpenChange={() => setDetail(null)}>
        {detail && <DialogContent className="left-auto right-0 top-0 h-dvh max-h-dvh translate-x-0 translate-y-0 content-start rounded-none">
          <DialogTitle>{detail.name}</DialogTitle>
          <DialogDescription>{[officeName(detail.office_id), floorName(detail)].filter(Boolean).join(" · ")}</DialogDescription>
          <h3 className="font-semibold">Checklist ({detail.checklist_items.length})</h3>
          <ol className="list-decimal space-y-2 pl-5">{detail.checklist_items.map(item =>
            <li key={item.code}>{item.label}{!item.required && " (opsional)"}</li>)}</ol>
          {detail.instruction && <p className="whitespace-pre-wrap"><strong>Catatan</strong><br />{detail.instruction}</p>}
          {canManage && <Button onClick={() => { setDetail(null); editArea(detail); }}>Edit Area</Button>}
        </DialogContent>}
      </Dialog>
      <Dialog open={areaDialogOpen} onOpenChange={setAreaDialogOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{editingArea ? `Edit Area · ${editingArea.name}` : "Tambah Area"}</DialogTitle>
            <DialogDescription>{editingArea ? "Publikasi berlaku untuk penugasan baru. Tugas sebelumnya tetap memakai versi saat ditugaskan." : "Tentukan lokasi, instruksi kerja, dan langkah yang harus diperiksa petugas."}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Lokasi</span>
              {editingArea ? <span className="text-sm">{officeName(editingArea.office_id)}</span> : <OfficePicker
                value={areaForm.office_id}
                onChange={(value) => setAreaForm((current) => ({ ...current, office_id: value, floor_label: "" }))}
                ariaLabel="Lokasi area"
                placeholder="Pilih lokasi"
              />}
            </label>

            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Nama area</span>
              <Input
                value={areaForm.name}
                onChange={(event) => setAreaForm((current) => ({ ...current, name: event.target.value }))}
                placeholder="Lobby & Resepsionis"
              />
            </label>
            <label className="grid gap-1 text-sm">Lantai (opsional)
              <Input list="floor-options" value={areaForm.floor_label} placeholder="Pilih atau ketik lantai"
                onChange={event => setAreaForm({...areaForm, floor_label: event.target.value})} />
              <datalist id="floor-options">{formFloors.map(name => <option key={name} value={name} />)}</datalist>
            </label>
          </div>

          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Catatan</span>
            <Textarea
              value={areaForm.instruction}
              onChange={(event) => setAreaForm((current) => ({ ...current, instruction: event.target.value }))}
              placeholder="Contoh: utamakan area dekat pintu masuk"
            />
          </label>

          <details className="space-y-3 text-sm">
            <summary className="cursor-pointer font-medium">Pengaturan tambahan</summary>

          <label className="flex items-center gap-2 text-sm font-medium">
            <input type="checkbox" checked={areaForm.is_priority}
              onChange={(event) => setAreaForm((current) => ({ ...current, is_priority: event.target.checked }))} />
            Area prioritas
          </label>
          </details>
          <Select aria-label="Salin dari area lain" value="" onChange={event => {
            const source = formAreas.find(area => area.id === event.target.value);
            if (source) setAreaForm({...areaForm, items: source.checklist_items.map(item => ({...item}))});
          }}>
            <option value="">Salin dari area lain</option>
            {formAreas.filter(area => !area.is_floor && area.id !== editingArea?.id && area.status === "active").map(area =>
              <option key={area.id} value={area.id}>{[area.name, floorName(area)].filter(Boolean).join(" · ")}</option>)}
          </Select>

          <div className="flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <p className="text-sm font-medium">Checklist</p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setAreaForm((current) => ({
                  ...current,
                  items: [...current.items, { code: "", label: "", required: true }],
                }))}
              >
                <Plus aria-hidden="true" /> Tambah tugas
              </Button>
            </div>
            {areaForm.items.map((item, index) => (
              <div key={index} className="grid grid-cols-[1fr_auto_auto] items-center gap-2">

                <Input
                  value={item.label}
                  onChange={(event) => setAreaForm((current) => ({
                    ...current,
                    items: current.items.map((row, i) => i === index ? { ...row, label: event.target.value } : row),
                  }))}
                  placeholder="Deskripsi tugas"
                  aria-label={`Label checklist ${index + 1}`}
                />
                <label className="flex items-center gap-1 text-xs">
                  <Checkbox
                    checked={item.required}
                    onChange={(event) => setAreaForm((current) => ({
                      ...current,
                      items: current.items.map((row, i) => i === index ? { ...row, required: event.target.checked } : row),
                    }))}
                    aria-label={`Wajib checklist ${index + 1}`}
                  />
                  Wajib
                </label>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`Hapus checklist ${index + 1}`}
                  onClick={() => setAreaForm((current) => ({
                    ...current,
                    items: current.items.length === 1 ? current.items : current.items.filter((_, i) => i !== index),
                  }))}
                >
                  <Trash2 aria-hidden="true" />
                </Button>
                <div className="col-span-full flex gap-1">
                  <Button type="button" size="sm" variant="ghost" disabled={index === 0}
                    onClick={() => moveItem(index, -1)} aria-label={`Naikkan langkah ${index + 1}`}>Naik</Button>
                  <Button type="button" size="sm" variant="ghost" disabled={index === areaForm.items.length - 1}
                    onClick={() => moveItem(index, 1)} aria-label={`Turunkan langkah ${index + 1}`}>Turun</Button>
                </div>
              </div>
            ))}
          </div>

          {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setAreaDialogOpen(false)}>Batal</Button>
            <Button onClick={submitArea} disabled={createArea.isPending}>
              {createArea.isPending ? "Menyimpan..." : editingArea ? "Terbitkan checklist" : "Simpan Area"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={assignmentDialogOpen} onOpenChange={setAssignmentDialogOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>Hubungkan Area ke Shift Cleaning</DialogTitle>
            <DialogDescription>Pilih area, lalu pilih petugas kebersihan yang sudah terjadwal di lokasi tersebut.</DialogDescription>
          </DialogHeader>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Area</span>
              <Select
                value={assignmentForm.cleaning_area_id}
                onChange={(event) => {
                  setFormError(null);
                  setAssignmentForm({ ...EMPTY_ASSIGNMENT, cleaning_area_id: event.target.value });
                }}
              >
                <option value="">Pilih area</option>
                {(areasQuery.data ?? []).filter((area) => area.status === "active" && !area.is_floor && !area.parent_area_id && !area.inspection_required && (area.workers_required ?? 1) === 1).map((area) => (
                  <option key={area.id} value={area.id}>{area.name}</option>
                ))}
              </Select>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Petugas dan shift</span>
              <Select
                value={assignmentForm.roster_assignment_id}
                onChange={(event) => selectRoster(event.target.value)}
                disabled={!assignmentOfficeId || rosterQuery.isPending || rosterQuery.isError}
              >
                <option value="">Pilih petugas terjadwal</option>
                {rosterAssignments.map((item) => (
                  <option key={item.id} value={item.id}>
                    {cleaningEmployeeNames.get(item.employee_id) ?? "Karyawan"} · {item.duty_date} ·{" "}
                    {formatWindow(item.planned_start, item.planned_end, assignmentTimezone)}
                  </option>
                ))}
              </Select>
              {rosterQuery.isError && <span className="text-sm text-destructive">Jadwal gagal dimuat. <Button variant="link" size="sm" onClick={() => rosterQuery.refetch()}>Coba lagi</Button></span>}
              {assignmentOfficeId && rosterQuery.isSuccess && !rosterAssignments.length && (
                <span className="text-sm text-muted-foreground">Belum ada roster kebersihan aktif untuk lokasi dan tanggal ini.</span>
              )}
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Mulai ({siteTime.label})</span>
              <Input
                type="datetime-local"
                value={assignmentForm.planned_start}
                onChange={(event) => setAssignmentForm((current) => ({ ...current, planned_start: event.target.value }))}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Selesai ({siteTime.label})</span>
              <Input
                type="datetime-local"
                value={assignmentForm.planned_end}
                onChange={(event) => setAssignmentForm((current) => ({ ...current, planned_end: event.target.value }))}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Urutan</span>
              <Input
                type="number"
                min={0}
                max={1000}
                value={assignmentForm.sequence}
                onChange={(event) => setAssignmentForm((current) => ({ ...current, sequence: event.target.value }))}
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Supervisor (opsional)</span>
              <EmployeePicker
                value={assignmentForm.supervisor_employee_id}
                onChange={(value) => setAssignmentForm((current) => ({ ...current, supervisor_employee_id: value }))}
                ariaLabel="Supervisor area"
                placeholder="Pilih supervisor"
                params={assignmentOfficeId ? { office_id: assignmentOfficeId, service_line: "cleaning" } : undefined}
              />
            </label>
          </div>
          <label className="flex flex-col gap-1">
            <span className="text-sm font-medium">Instruksi khusus (opsional)</span>
            <Textarea
              value={assignmentForm.instruction_override}
              onChange={(event) => setAssignmentForm((current) => ({ ...current, instruction_override: event.target.value }))}
              placeholder="Override instruksi area untuk penugasan ini"
            />
          </label>

          {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setAssignmentDialogOpen(false)}>Batal</Button>
            <Button onClick={submitAssignment} disabled={createAssignment.isPending || !selectedRoster}>
              {createAssignment.isPending ? "Menyimpan..." : "Simpan Penugasan"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
