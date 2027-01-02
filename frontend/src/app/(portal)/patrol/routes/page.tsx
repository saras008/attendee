"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, GripVertical, MapPinPlus, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { OfficePicker } from "@/components/shared/entity-pickers";
import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/components/ui/toast";
import { formatDateTime } from "@/lib/utils";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { hasAnyRole } from "@/lib/auth/permissions";
import { DEFAULT_TIMEZONE, localDateIn } from "@/lib/timezone";
import type {
  GuardCheckpoint,
  PatrolRoute,
  PatrolRouteAssignment,
  PatrolAssignmentProgress,
  SecurityScheduleOption,
} from "@/lib/api/types";

import { CheckpointCatalog } from "./checkpoint-catalog";
import { CheckpointMap } from "./checkpoint-map";
import { CheckpointLabel } from "./checkpoint-label";
import { ShiftOperations, roundStatus } from "./shift-operations";

const MANAGE_ROLES = [
  "super_admin",
  "hr_admin",
  "office_admin",
  "bujp_admin",
  "squad_leader",
  "korlap",
];

type RouteForm = { office_id: string; code: string; name: string; description: string };
type CheckpointForm = {
  office_id: string;
  name: string;
  code: string;
  qr_token: string;
  verification_method: "qr_gps" | "qr_primary";
  indoor_reference: string;
  requires_scan_photo: boolean;
  change_reason: string;
  latitude: string;
  longitude: string;
  geofence_radius_meters: string;
};
type AssignmentForm = { route_id: string; employee_id: string; duty_date: string };
type SkipForm = { checkpoint_id: string; reason: string; note: string };

const EMPTY_ROUTE: RouteForm = { office_id: "", code: "", name: "", description: "" };
const EMPTY_CHECKPOINT: CheckpointForm = {
  office_id: "",
  name: "",
  code: "",
  qr_token: "",
  verification_method: "qr_gps",
  indoor_reference: "",
  requires_scan_photo: false,
  change_reason: "",
  latitude: "",
  longitude: "",
  geofence_radius_meters: "50",
};
const EMPTY_ASSIGNMENT: AssignmentForm = { route_id: "", employee_id: "", duty_date: "" };
const EMPTY_SKIP: SkipForm = { checkpoint_id: "", reason: "not_scanned", note: "" };

export default function PatrolRoutesPage() {
  const { session } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const canManage = hasAnyRole(session?.permissions, MANAGE_ROLES);

  const [officeId, setOfficeId] = useState("");
  const [tab, setTab] = useState<string>();
  const currentTab = tab ?? (hasAnyRole(session?.permissions, ["squad_leader", "korlap"]) ? "shift" : "routes");
  const [requestedRoute, setRequestedRoute] = useState<string>();
  const [routeSearch, setRouteSearch] = useState("");
  const [assignmentSearch, setAssignmentSearch] = useState("");
  const [assignmentStatus, setAssignmentStatus] = useState("");
  const [assignmentShift, setAssignmentShift] = useState("");
  const [routeDialogOpen, setRouteDialogOpen] = useState(false);
  const [routeForm, setRouteForm] = useState<RouteForm>(EMPTY_ROUTE);
  const [checkpointDialogOpen, setCheckpointDialogOpen] = useState(false);
  const [editingCheckpoint, setEditingCheckpoint] = useState<GuardCheckpoint | null>(null);
  const [labelSaved, setLabelSaved] = useState(false);
  const [reviewOrder, setReviewOrder] = useState(false);
  const [checkpointSearch, setCheckpointSearch] = useState("");
  const [selectedPoints, setSelectedPoints] = useState<GuardCheckpoint[]>([]);
  const [checkpointForm, setCheckpointForm] = useState<CheckpointForm>(EMPTY_CHECKPOINT);
  const [editorRoute, setEditorRoute] = useState<PatrolRoute | null>(null);
  const [orderOverride, setOrderOverride] = useState<string[] | null>(null);
  const [assignmentDialogOpen, setAssignmentDialogOpen] = useState(false);
  const [assignmentForm, setAssignmentForm] = useState<AssignmentForm>(EMPTY_ASSIGNMENT);
  const [reviewAssignment, setReviewAssignment] = useState<PatrolRouteAssignment | null>(null);
  const [assignmentDate, setAssignmentDate] = useState(() => localDateIn(DEFAULT_TIMEZONE));
  const [skipAssignment, setSkipAssignment] = useState<PatrolRouteAssignment | null>(null);
  const [skipForm, setSkipForm] = useState<SkipForm>(EMPTY_SKIP);
  const [formError, setFormError] = useState<string | null>(null);
  const [dragIndex, setDragIndex] = useState<number | null>(null);

  const routesQuery = useQuery({
    queryKey: ["guard", "routes", officeId],
    queryFn: () => api.get<PatrolRoute[]>(endpoints.guard.routes, {
      params: { office_id: officeId || undefined, include_archived: true },
    }),
  });
  const checkpointsQuery = useQuery({
    queryKey: ["guard", "checkpoints", editorRoute?.office_id ?? officeId],
    queryFn: () => api.get<{ items: GuardCheckpoint[] }>(endpoints.guard.checkpoints, {
      params: {
        page: 1,
        page_size: 100,
        ...(editorRoute?.office_id ?? officeId ? { office_id: editorRoute?.office_id ?? officeId } : {}),
      },
    }),
    enabled: editorRoute !== null,
  });
  const checkpointSearchQuery = useQuery({
    queryKey: ["guard", "checkpoint-catalog", editorRoute?.office_id, checkpointSearch.trim()],
    queryFn: () => api.get<{ items: GuardCheckpoint[] }>(endpoints.guard.checkpointCatalog, {
      params: { office_id: editorRoute?.office_id, status: "active", search: checkpointSearch.trim(), page: 1, page_size: 20 },
    }),
    enabled: Boolean(editorRoute?.office_id && checkpointSearch.trim()),
  });
  const routeCheckpointsQuery = useQuery({
    queryKey: ["guard", "route-checkpoints", editorRoute?.id],
    queryFn: () => api.get<Array<{ position: number; checkpoint: GuardCheckpoint }>>(
      endpoints.guard.routeCheckpoints(editorRoute!.id),
    ),
    enabled: editorRoute !== null,
  });
  const assignmentsQuery = useQuery({
    queryKey: ["guard", "route-assignments", officeId, assignmentDate],
    queryFn: () => api.get<PatrolRouteAssignment[]>(endpoints.guard.routeAssignments, {
      params: { office_id: officeId || undefined, duty_date: assignmentDate || undefined },
    }),
  });
  const assignmentRoute = (routesQuery.data ?? []).find((route) => route.id === assignmentForm.route_id);
  const scheduleQuery = useQuery({
    queryKey: ["guard", "security-schedule", assignmentRoute?.office_id, assignmentForm.duty_date],
    queryFn: () => api.get<SecurityScheduleOption[]>(endpoints.guard.securitySchedule, {
      params: { office_id: assignmentRoute!.office_id, duty_date: assignmentForm.duty_date },
    }),
    enabled: assignmentDialogOpen && Boolean(assignmentRoute && assignmentForm.duty_date),
  });

  const detailId = reviewAssignment?.id ?? skipAssignment?.id;
  const progress = useQuery({
    queryKey: ["guard", "assignment-progress", detailId],
    queryFn: () => api.get<PatrolAssignmentProgress>(endpoints.guard.routeProgress(detailId!)),
    enabled: Boolean(detailId),
    staleTime: 0,
  });
  const points = progress.data?.checkpoints ?? [];
  const missingCount = points.filter((point) => point.status === "missing").length;
  const readyRoutes = (routesQuery.data ?? []).filter((route) => route.status === "active" && route.checkpoint_count > 0);

  const visibleRoutes = (routesQuery.data ?? []).filter((row) =>
    `${row.name} ${row.code}`.toLowerCase().includes(routeSearch.trim().toLowerCase()));
  const visibleAssignments = (assignmentsQuery.data ?? []).filter((row) =>
    `${row.route_name} ${row.route_code} ${row.employee_name ?? ""} ${row.employee_number ?? ""}`.toLowerCase()
      .includes(assignmentSearch.trim().toLowerCase())
    && (!assignmentShift || row.shift_id === assignmentShift)
    && (!assignmentStatus || roundStatus(row, assignmentsQuery.dataUpdatedAt) === assignmentStatus));
  const assignmentShifts = useQuery({
    queryKey: ["guard", "security-schedule", officeId, assignmentDate],
    queryFn: () => api.get<SecurityScheduleOption[]>(endpoints.guard.securitySchedule, {
      params: { office_id: officeId, duty_date: assignmentDate },
    }),
    enabled: Boolean(canManage && officeId && assignmentDate && currentTab === "assignments"),
  });
  const shifts = [...new Map(assignmentShifts.data?.map((row) => [row.shift_id, row.shift_name])).entries()];

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["guard", "shift-operations"] });
    void queryClient.invalidateQueries({ queryKey: ["guard", "routes"] });
    void queryClient.invalidateQueries({ queryKey: ["guard", "checkpoints"] });
    void queryClient.invalidateQueries({ queryKey: ["guard", "checkpoint-catalog"] });
    void queryClient.invalidateQueries({ queryKey: ["guard", "route-checkpoints"] });
    void queryClient.invalidateQueries({ queryKey: ["guard", "route-assignments"] });
    void queryClient.invalidateQueries({ queryKey: ["guard", "assignment-progress"] });
  };

  const createRoute = useMutation({
    mutationFn: (payload: RouteForm) => api.post<PatrolRoute>(endpoints.guard.routes, { ...payload, status: "draft" }),
    onSuccess: (route) => {
      invalidate();
      setRouteDialogOpen(false);
      setRouteForm(EMPTY_ROUTE);
      setFormError(null);
      openEditor(route);
      toast({ title: "Draf rute tersimpan", variant: "success" });
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const createCheckpoint = useMutation({
    mutationFn: (payload: CheckpointForm) => {
      const fields = {
        name: payload.name.trim(), code: payload.code.trim(),
        latitude: payload.latitude.trim() ? Number(payload.latitude) : null,
        longitude: payload.longitude.trim() ? Number(payload.longitude) : null,
        ...(editingCheckpoint || payload.verification_method === "qr_primary" ? {
          verification_method: payload.verification_method, indoor_reference: payload.indoor_reference.trim() || null,
        } : {}),
        geofence_radius_meters: Number(payload.geofence_radius_meters || "50"),
        ...(editingCheckpoint || payload.requires_scan_photo ? { requires_scan_photo: payload.requires_scan_photo } : {}),
        ...(payload.change_reason.trim() ? { reason: payload.change_reason.trim() } : {}),
      };
      return editingCheckpoint
        ? api.patch<GuardCheckpoint>(endpoints.guard.checkpoint(editingCheckpoint.id), {
          ...fields, ...(payload.qr_token ? { qr_token: payload.qr_token } : {}),
        })
        : api.post<GuardCheckpoint>(endpoints.guard.checkpoints, {
          ...fields, office_id: payload.office_id, qr_token: payload.qr_token,
        });
    },
    onSuccess: (point) => {
      invalidate();
      if (!editingCheckpoint && editorRoute && point.id) {
        setSelectedPoints((items) => [...items, point]);
        setOrderOverride([...orderedIds, point.id]);
      }
      if (checkpointForm.qr_token) {
        setLabelSaved(true);
      } else {
        setCheckpointDialogOpen(false);
        setCheckpointForm(EMPTY_CHECKPOINT);
      }
      setFormError(null);
      toast({ title: "Checkpoint tersimpan", variant: "success" });
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const saveOrder = useMutation({
    mutationFn: async ({ id, items, activate }: { id: string; items: Array<{ checkpoint_id: string; position: number }>; activate?: boolean }) => {
      await api.put(endpoints.guard.routeCheckpoints(id), { items });
      if (activate) await api.patch(endpoints.guard.updateRoute(id), { status: "active" });
    },
    onSuccess: () => {
      invalidate();
      setEditorRoute(null);
      setFormError(null);
      toast({ title: "Urutan checkpoint tersimpan", variant: "success" });
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const createAssignment = useMutation({
    mutationFn: (payload: AssignmentForm) =>
      api.post<PatrolRouteAssignment>(endpoints.guard.routeAssignments, payload),
    onSuccess: () => {
      invalidate();
      setAssignmentDialogOpen(false);
      setAssignmentForm(EMPTY_ASSIGNMENT);
      setFormError(null);
      toast({ title: "Rute ditugaskan", variant: "success" });
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const orderedIds =
    orderOverride ?? routeCheckpointsQuery.data?.map((row) => row.checkpoint.id) ?? [];
  const finalize = useMutation({
    mutationFn: ({ id, token }: { id: string; token: string }) => api.post(endpoints.guard.finalizeRoute(id), { preview_token: token }),
    onSuccess: () => {
      invalidate();
      setFormError(null);
      setReviewAssignment(null);
      toast({ title: "Patroli difinalisasi", description: "Checkpoint tanpa scan tercatat sebagai terlewat.", variant: "success" });
    },
    onError: (error: Error) => { setFormError(error.message); void progress.refetch(); },
  });

  const createSkip = useMutation({
    mutationFn: (payload: SkipForm & { route_assignment_id: string }) =>
      api.post(endpoints.guard.routeSkips, payload),
    onSuccess: () => {
      invalidate();
      setSkipAssignment(null);
      setSkipForm(EMPTY_SKIP);
      setFormError(null);
      toast({ title: "Catatan terlewat tersimpan", variant: "success" });
    },
    onError: (error: Error) => setFormError(error.message),
  });

  const checkpoints = checkpointsQuery.data?.items ?? [];
  const searchPoints = checkpointSearchQuery.data?.items ?? [];
  const checkpointById = new Map([
    ...selectedPoints, ...(routeCheckpointsQuery.data ?? []).map((row) => row.checkpoint), ...checkpoints, ...searchPoints,
  ].map((item) => [item.id, item]));
  const available = (checkpointSearch.trim() ? searchPoints : checkpoints)
    .filter((item) => item.status === "active" && !orderedIds.includes(item.id));
  const securitySchedule = scheduleQuery.data ?? [];

  function openEditor(route: PatrolRoute) {
    setFormError(null);
    setEditorRoute(route);
    setOrderOverride(null);
    setReviewOrder(false);
    setCheckpointSearch("");
    setSelectedPoints([]);
  }

  function openCheckpoint(point?: GuardCheckpoint, site = officeId) {
    setFormError(null);
    setEditingCheckpoint(point ?? null);
    setLabelSaved(false);
    setCheckpointForm(point ? {
      office_id: point.office_id, name: point.name, code: point.code, qr_token: "",
      verification_method: point.verification_method ?? "qr_gps", indoor_reference: point.indoor_reference ?? "",
      requires_scan_photo: point.requires_scan_photo ?? false, change_reason: "",
      latitude: point.latitude == null ? "" : String(point.latitude), longitude: point.longitude == null ? "" : String(point.longitude),
      geofence_radius_meters: String(point.geofence_radius_meters),
    } : { ...EMPTY_CHECKPOINT, office_id: site });
    setCheckpointDialogOpen(true);
  }

  function move(index: number, direction: -1 | 1) {
    const next = [...orderedIds];
    const target = index + direction;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    setOrderOverride(next);
  }

  function drop(target: number) {
    if (dragIndex === null || dragIndex === target) return;
    const next = [...orderedIds];
    const [moved] = next.splice(dragIndex, 1);
    next.splice(target, 0, moved);
    setOrderOverride(next);
    setDragIndex(null);
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Patroli — Rute"
        description="Atur rute dan titik pemeriksaan, lalu jadwalkan putaran patroli untuk petugas sekuriti."
      />
      <div className="flex flex-wrap items-center gap-2">
        <OfficePicker
          value={officeId}
          onChange={(value) => { setOfficeId(value); setRequestedRoute(undefined); setAssignmentShift(""); }}
          placeholder="Semua lokasi"
          ariaLabel="Filter site rute"
          className="w-56"
        />
        {canManage ? (
          <>
            <Button variant="outline" onClick={() => openCheckpoint()}>
              <MapPinPlus className="text-blue-700" aria-hidden="true" /> Buat Checkpoint
            </Button>
            <Button className="bg-blue-700 hover:bg-blue-800" onClick={() => { setFormError(null); setRouteForm({ ...EMPTY_ROUTE, office_id: officeId }); setRouteDialogOpen(true); }}>
              <Plus aria-hidden="true" /> Buat Rute
            </Button>
          </>
        ) : null}
      </div>

      {!canManage ? (
        <EmptyState kind="forbidden" title="Akses pengelolaan terbatas" description="Hanya peran manajemen operasional yang dapat menyusun rute patroli." />
      ) : null}

      <Tabs value={currentTab} onValueChange={setTab} className="gap-5">
        <TabsList className="gap-2 border-slate-200 pb-2 [&>button]:rounded-lg [&>button]:border-0 [&>button]:px-4 [&>button[aria-selected=true]]:bg-indigo-100 [&>button[aria-selected=true]]:font-semibold [&>button[aria-selected=true]]:text-indigo-900">
          {canManage && <TabsTrigger value="shift">Shift Ini</TabsTrigger>}
          <TabsTrigger value="routes">Daftar Rute</TabsTrigger>
          <TabsTrigger value="assignments">Penugasan Rute</TabsTrigger>
          {canManage && <TabsTrigger value="checkpoints">Daftar Checkpoint</TabsTrigger>}
        </TabsList>

        {canManage && <TabsContent value="shift">
          <ShiftOperations key={`${officeId}:${requestedRoute ?? ""}`} officeId={officeId} date={assignmentDate}
            setDate={setAssignmentDate} routes={readyRoutes} requestedRoute={requestedRoute}
            onReview={(round) => { setFormError(null); setReviewAssignment(round); }} />
        </TabsContent>}

        {canManage && <TabsContent value="checkpoints">
          <CheckpointCatalog key={officeId} officeId={officeId} onAdd={() => openCheckpoint()} onEdit={openCheckpoint} />
        </TabsContent>}

        <TabsContent value="routes">
          <Card className="border-slate-200 shadow-sm">
            <CardContent>
              <Input className="mb-4 max-w-sm" aria-label="Cari rute" placeholder="Cari nama atau kode rute" value={routeSearch} onChange={(event) => setRouteSearch(event.target.value)} />
              {routesQuery.isPending ? (
                <p className="py-8 text-center text-sm text-muted-foreground">Memuat rute...</p>
              ) : visibleRoutes.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <caption className="sr-only">Daftar rute patroli</caption>
                    <thead>
                      <tr className="border-b text-xs text-muted-foreground">
                        <th scope="col" className="pb-2 font-medium">Rute</th>
                        <th scope="col" className="pb-2 font-medium">Kode</th>
                        <th scope="col" className="pb-2 font-medium">Checkpoint</th>
                        <th scope="col" className="pb-2 font-medium">Status</th>
                        <th scope="col" className="pb-2 text-right font-medium">Aksi</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {visibleRoutes.map((route) => (
                        <tr key={route.id}>
                          <td className="py-3 font-medium">{route.name}</td>
                          <td className="py-3 font-mono">{route.code}</td>
                          <td className="py-3 tabular-nums">{route.checkpoint_count}</td>
                          <td className="py-3"><Badge variant={route.status === "active" && route.checkpoint_count > 0 ? "success" : "secondary"}>
                            {route.status === "archived" ? "Diarsipkan" : route.status === "draft" ? "Draf" : route.checkpoint_count > 0 ? "Siap ditugaskan" : "Perlu tinjau checkpoint"}
                          </Badge></td>
                          <td className="py-3 text-right">
                            {canManage && readyRoutes.some((item) => item.id === route.id) && (
                              <Button size="sm" variant="ghost" onClick={() => {
                                setOfficeId(route.office_id); setRequestedRoute(route.id); setTab("shift");
                              }}>Jadwalkan Putaran</Button>
                            )}
                            <Button size="sm" variant="outline" onClick={() => openEditor(route)} disabled={!canManage || route.status === "archived"}>
                              Atur Urutan Checkpoint
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState title={routeSearch.trim() ? "Rute tidak ditemukan" : "Belum ada rute patroli"} description={routeSearch.trim() ? "Coba nama atau kode rute lain." : "Buat draf rute, susun checkpoint, lalu aktifkan rute agar bisa dijadwalkan."} />
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="assignments">
          <Card className="border-slate-200 shadow-sm">
            <CardContent>
              <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
                <label className="grid gap-1 text-sm font-medium">Tanggal penugasan
                  <Input type="date" value={assignmentDate} onChange={(event) => { setAssignmentDate(event.target.value); setAssignmentShift(""); }} />
                </label>
                <Input className="max-w-xs" aria-label="Cari penugasan" placeholder="Cari rute atau petugas" value={assignmentSearch} onChange={(event) => setAssignmentSearch(event.target.value)} />
                <Select aria-label="Status putaran" className="w-auto" value={assignmentStatus} onChange={(event) => setAssignmentStatus(event.target.value)}>
                  <option value="">Semua status</option><option value="vacant">Belum ditugaskan</option><option value="upcoming">Terjadwal</option>
                  <option value="active">Berlangsung</option><option value="ended">Perlu ditinjau</option><option value="completed">Selesai</option>
                </Select>
                {shifts.length > 0 && <Select aria-label="Filter shift" className="w-auto" value={assignmentShift} onChange={(event) => setAssignmentShift(event.target.value)}>
                  <option value="">Semua shift</option>{shifts.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                </Select>}
                <Button variant="outline" onClick={() => {
                  setFormError(null);
                  setAssignmentForm({ ...EMPTY_ASSIGNMENT, duty_date: assignmentDate, route_id: readyRoutes[0]?.id ?? "" });
                  setAssignmentDialogOpen(true);
                }} disabled={!canManage || !readyRoutes.length}>
                  <Plus aria-hidden="true" /> Tugaskan Rute
                </Button>
              </div>
              {canManage && readyRoutes.length === 0 && <p className="mb-3 text-sm text-muted-foreground">
                Buka Daftar Rute, tambahkan checkpoint aktif, lalu aktifkan rute agar bisa ditugaskan.
              </p>}
              {assignmentsQuery.isError ? <p role="alert" className="text-sm text-destructive">{assignmentsQuery.error.message}</p>
              : assignmentsQuery.isPending ? <p className="text-sm">Memuat penugasan…</p>
              : visibleAssignments.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <caption className="sr-only">Daftar penugasan rute patroli</caption>
                    <thead>
                      <tr className="border-b text-xs text-muted-foreground">
                        <th scope="col" className="pb-2 font-medium">Rute</th>
                        <th scope="col" className="pb-2 font-medium">Petugas</th>
                        <th scope="col" className="pb-2 font-medium">Tanggal tugas</th>
                        <th scope="col" className="pb-2 font-medium">Progres</th>
                        <th scope="col" className="pb-2 text-right font-medium">Aksi</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {visibleAssignments.map((item) => (
                        <tr key={item.id}>
                          <td className="py-3">
                            <p className="font-medium">{item.route_name}</p>
                            <p className="font-mono text-xs text-muted-foreground">{item.route_code}</p>
                          </td>
                          <td className="py-3">
                            <p className="font-medium">{item.employee_name ?? "Belum ditugaskan"}</p>
                            <p className="text-xs text-muted-foreground">{item.employee_number}</p>
                          </td>
                          <td className="py-3">{item.duty_date}
                            {item.planned_start && item.planned_end && <p className="text-xs text-muted-foreground">
                              {formatDateTime(item.planned_start)} – {formatDateTime(item.planned_end)}
                            </p>}
                          </td>
                          <td className="py-3">
                            <Badge variant={item.finalized_at ? "success" : "secondary"}>{item.finalized_at ? "Difinalisasi" : "Terbuka"}</Badge>
                            <p className="text-xs">{item.scanned_count ?? 0}/{item.checkpoint_total ?? 0} dipindai · {item.skipped_count ?? 0} terlewat</p>
                          </td>
                          <td className="py-3 text-right">
                            <div className="flex justify-end gap-2">
                              <Button size="sm" variant="outline" disabled={!canManage || Boolean(item.finalized_at)} onClick={() => { setFormError(null); setSkipForm(EMPTY_SKIP); setSkipAssignment(item); }}>
                                Tandai Terlewat
                              </Button>
                              <Button size="sm" variant="outline" disabled={!canManage} onClick={() => { setFormError(null); setReviewAssignment(item); }}>
                                {item.finalized_at ? "Lihat hasil" : "Tinjau hasil"}
                              </Button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState title="Belum ada penugasan rute" description="Coba ubah tanggal atau filter. Untuk menjadwalkan putaran dengan jam tertentu, buka Shift Ini." />
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      <Dialog open={routeDialogOpen} onOpenChange={setRouteDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Buat Rute Patroli</DialogTitle>
            <DialogDescription>Pilih lokasi patroli dan simpan rute sebagai draf. Setelah itu, tambahkan dan urutkan checkpoint.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Lokasi patroli</span>
              <OfficePicker value={routeForm.office_id} onChange={(value) => setRouteForm((current) => ({ ...current, office_id: value }))} ariaLabel="Lokasi rute" placeholder="Pilih lokasi" />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Kode</span>
              <Input value={routeForm.code} onChange={(event) => setRouteForm((current) => ({ ...current, code: event.target.value }))} placeholder="RUTE-A" />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Nama rute</span>
              <Input value={routeForm.name} onChange={(event) => setRouteForm((current) => ({ ...current, name: event.target.value }))} placeholder="Rute Pagi" />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Deskripsi</span>
              <Textarea value={routeForm.description} onChange={(event) => setRouteForm((current) => ({ ...current, description: event.target.value }))} />
            </label>
            {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setRouteDialogOpen(false)}>Batal</Button>
            <Button disabled={createRoute.isPending} onClick={() => {
              if (!routeForm.office_id || !routeForm.code.trim() || !routeForm.name.trim()) {
                setFormError("Site, kode, dan nama wajib diisi.");
                return;
              }
              createRoute.mutate(routeForm);
            }}>Simpan Draf Rute</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={editorRoute !== null} onOpenChange={(open) => { if (!open) setEditorRoute(null); }}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>{reviewOrder ? "Tinjau Rute" : "Susun Checkpoint"} — {editorRoute?.name}</DialogTitle>
            <DialogDescription>{reviewOrder ? "Pastikan urutan checkpoint sesuai sebelum mengaktifkan rute." : "Pilih checkpoint dari lokasi rute ini. Gunakan tombol panah atau tarik baris untuk mengatur urutan kunjungan."}</DialogDescription>
          </DialogHeader>
          {reviewOrder ? <ol className="list-inside list-decimal space-y-2 text-sm">
            {orderedIds.map((id) => <li key={id}>{checkpointById.get(id)?.name ?? id}</li>)}
          </ol> : routeCheckpointsQuery.isPending ? (
            <p className="py-6 text-center text-sm text-muted-foreground">Memuat urutan...</p>
          ) : (
            <div
              className="flex flex-col gap-2"
              onDragOver={(event) => event.preventDefault()}
            >
              {orderedIds.length === 0 ? (
                <p className="text-sm text-muted-foreground">Belum ada checkpoint dalam rute ini.</p>
              ) : (
                orderedIds.map((id, index) => (
                  <div
                    key={id}
                    draggable
                    onDragStart={() => setDragIndex(index)}
                    onDragOver={(event) => event.preventDefault()}
                    onDrop={() => drop(index)}
                    className="flex items-center gap-2 rounded-md border bg-white p-2"
                  >
                    <GripVertical className="size-4 text-muted-foreground" aria-hidden="true" />
                    <span className="w-6 text-xs tabular-nums text-muted-foreground">{index + 1}</span>
                    <span className="flex-1 text-sm">{checkpointById.get(id)?.name ?? id}
                      {checkpointById.get(id)?.status === "inactive" && " · Nonaktif"}
                    </span>
                    <Button size="icon" variant="ghost" aria-label={`Naikkan ${index + 1}`} onClick={() => move(index, -1)}><ArrowUp aria-hidden="true" /></Button>
                    <Button size="icon" variant="ghost" aria-label={`Turunkan ${index + 1}`} onClick={() => move(index, 1)}><ArrowDown aria-hidden="true" /></Button>
                    <Button size="icon" variant="ghost" aria-label={`Hapus ${index + 1}`} onClick={() => setOrderOverride(orderedIds.filter((_, i) => i !== index))}><Trash2 aria-hidden="true" /></Button>
                  </div>
                ))
              )}
              <Input aria-label="Cari checkpoint untuk rute" placeholder="Cari checkpoint di lokasi ini" value={checkpointSearch}
                onChange={(event) => setCheckpointSearch(event.target.value)} />
              {checkpointSearchQuery.error && <p role="alert" className="text-sm text-destructive">{checkpointSearchQuery.error.message}</p>}
              <Select
                aria-label="Tambah checkpoint"
                value=""
                onChange={(event) => {
                  const point = checkpointById.get(event.target.value);
                  if (point) {
                    setSelectedPoints((items) => [...items, point]);
                    setOrderOverride([...orderedIds, point.id]);
                    setCheckpointSearch("");
                  }
                }}
              >
                <option value="">Tambah checkpoint…</option>
                {available.map((item) => (
                  <option key={item.id} value={item.id}>{item.name} ({item.code})</option>
                ))}
              </Select>
              <Button size="sm" variant="outline" className="self-start" onClick={() => openCheckpoint(undefined, editorRoute?.office_id)}>
                <Plus aria-hidden="true" /> Buat checkpoint
              </Button>
            </div>
          )}
          {formError && !checkpointDialogOpen && <p role="alert" className="text-sm text-destructive">{formError}</p>}
          <DialogFooter>
            <Button variant="outline" onClick={() => { if (reviewOrder) setReviewOrder(false); else setEditorRoute(null); }}>
              {reviewOrder ? "Kembali" : "Batal"}
            </Button>
            {editorRoute?.status === "draft" && !reviewOrder && <Button
              disabled={!orderedIds.length || orderedIds.some((id) => checkpointById.get(id)?.status === "inactive")}
              onClick={() => setReviewOrder(true)}>Tinjau Sebelum Aktivasi</Button>}

            <Button variant={editorRoute?.status === "draft" && !reviewOrder ? "outline" : "default"} disabled={saveOrder.isPending || routeCheckpointsQuery.isPending} onClick={() => {
              if (!editorRoute) return;
              saveOrder.mutate({
                id: editorRoute.id,
                items: orderedIds.map((id, index) => ({ checkpoint_id: id, position: index })),
                activate: reviewOrder && editorRoute.status === "draft",
              });
            }}>{reviewOrder ? "Aktifkan rute" : "Simpan Urutan"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={checkpointDialogOpen} onOpenChange={setCheckpointDialogOpen}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>{editingCheckpoint ? "Edit Checkpoint Patroli" : "Buat Checkpoint Patroli"}</DialogTitle>
            <DialogDescription>
              Checkpoint adalah titik pemeriksaan yang dipindai petugas saat patroli. Tentukan titiknya di peta, lalu cetak dan pasang label QR di lokasi tersebut.
            </DialogDescription>
          </DialogHeader>
          {labelSaved ? <CheckpointLabel token={checkpointForm.qr_token} name={checkpointForm.name} code={checkpointForm.code} printable /> : <div className="flex flex-col gap-3">
            {!editingCheckpoint && !editorRoute && <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Lokasi patroli</span>
              <OfficePicker value={checkpointForm.office_id} onChange={(value) => setCheckpointForm((current) => ({ ...current, office_id: value }))} ariaLabel="Lokasi checkpoint" placeholder="Pilih lokasi" />
            </label>}
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Nama checkpoint</span>
              <Input aria-label="Nama checkpoint" value={checkpointForm.name} onChange={(event) => setCheckpointForm((current) => ({ ...current, name: event.target.value }))} placeholder="Pintu Gerbang Utama" />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Kode</span>
              <Input aria-label="Kode checkpoint" value={checkpointForm.code} onChange={(event) => setCheckpointForm((current) => ({ ...current, code: event.target.value }))} placeholder="GATE-01" />
            </label>
            {!editingCheckpoint?.field_draft && <>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Token QR</span>
              <Input aria-label="Token QR" value={checkpointForm.qr_token} onChange={(event) => setCheckpointForm((current) => ({ ...current, qr_token: event.target.value }))} placeholder="Isi unik minimal 8 karakter" />
              <span className="text-xs text-muted-foreground">{editingCheckpoint ? "Kosongkan agar QR saat ini tetap berlaku." : "Gunakan token unik. Simpan label setelah membuat checkpoint."}</span>
            </label>
            <Button className="self-start" type="button" variant="outline" size="sm" onClick={() => {
              setCheckpointForm((form) => ({ ...form, qr_token: crypto.randomUUID() }));
            }}>Buat Token QR Otomatis</Button>
            {checkpointForm.qr_token.length >= 8 && <CheckpointLabel key={checkpointForm.qr_token} token={checkpointForm.qr_token} name={checkpointForm.name} code={checkpointForm.code} />}
            </>}
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={checkpointForm.requires_scan_photo} onChange={(event) => setCheckpointForm((form) => ({
                ...form, requires_scan_photo: event.target.checked,
              }))} />
              Titik kritis · wajibkan foto label dan area saat scan
            </label>
            {editingCheckpoint && <label className="grid gap-1 text-sm">
              Alasan perubahan
              <Textarea maxLength={500} value={checkpointForm.change_reason}
                onChange={(event) => setCheckpointForm((form) => ({ ...form, change_reason: event.target.value }))} />
            </label>}
            <label className="flex flex-col gap-1 text-sm font-medium">
              Metode verifikasi
              <Select value={checkpointForm.verification_method} onChange={(event) => setCheckpointForm((form) => ({
                ...form, verification_method: event.target.value === "qr_primary" ? "qr_primary" : "qr_gps",
              }))}>
                <option value="qr_gps">QR + GPS</option>
                <option value="qr_primary">QR utama (indoor)</option>
              </Select>
            </label>
            {checkpointForm.verification_method === "qr_primary" && <label className="flex flex-col gap-1 text-sm font-medium">
              Lantai atau penanda fisik
              <Input maxLength={200} placeholder="Contoh: Basement B2, pintu ruang pompa" value={checkpointForm.indoor_reference}
                onChange={(event) => setCheckpointForm((form) => ({ ...form, indoor_reference: event.target.value }))} />
              <span className="text-xs font-normal text-muted-foreground">Koordinat opsional. GPS di luar radius memerlukan tinjauan jika koordinat diisi.</span>
            </label>}
            <CheckpointMap latitude={checkpointForm.latitude} longitude={checkpointForm.longitude} radius={checkpointForm.geofence_radius_meters}
              onSelect={([latitude, longitude]) => setCheckpointForm((form) => ({ ...form, latitude: latitude.toFixed(6), longitude: longitude.toFixed(6) }))} />
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1">
                <span className="text-sm font-medium">Latitude</span>
                <Input aria-label="Latitude checkpoint" type="number" step="any" value={checkpointForm.latitude} onChange={(event) => setCheckpointForm((current) => ({ ...current, latitude: event.target.value }))} placeholder="-6.5149427" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-sm font-medium">Longitude</span>
                <Input aria-label="Longitude checkpoint" type="number" step="any" value={checkpointForm.longitude} onChange={(event) => setCheckpointForm((current) => ({ ...current, longitude: event.target.value }))} placeholder="106.8060391" />
              </label>
            </div>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Jarak maksimum pemindaian (meter)</span>
              <Input aria-label="Jarak maksimum pemindaian checkpoint" type="number" min="10" max="500" value={checkpointForm.geofence_radius_meters} onChange={(event) => setCheckpointForm((current) => ({ ...current, geofence_radius_meters: event.target.value }))} />
            </label>
            {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
          </div>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setCheckpointDialogOpen(false)}>{labelSaved ? "Selesai" : "Batal"}</Button>
            {!labelSaved && <Button disabled={createCheckpoint.isPending} onClick={() => {
              const latitude = Number(checkpointForm.latitude);
              const longitude = Number(checkpointForm.longitude);
              const radius = Number(checkpointForm.geofence_radius_meters || (checkpointForm.verification_method === "qr_primary" ? "50" : ""));
              if (!checkpointForm.office_id || !checkpointForm.name.trim() || !checkpointForm.code.trim()) {
                setFormError("Site, nama, dan kode checkpoint wajib diisi.");
                return;
              }
              if ((!editingCheckpoint || checkpointForm.qr_token) && checkpointForm.qr_token.length < 8) {
                setFormError("Token QR minimal 8 karakter.");
                return;
              }
              const indoor = checkpointForm.verification_method === "qr_primary";
              if (indoor && !checkpointForm.indoor_reference.trim()) {
                setFormError("Isi lantai atau penanda fisik checkpoint indoor.");
                return;
              }
              const hasCoordinates = Boolean(checkpointForm.latitude.trim() || checkpointForm.longitude.trim());
              if ((!indoor || hasCoordinates) && (
                !checkpointForm.latitude.trim() || !checkpointForm.longitude.trim() || !Number.isFinite(latitude)
                || latitude < -90 || latitude > 90 || !Number.isFinite(longitude) || longitude < -180 || longitude > 180
              )) {
                setFormError("Latitude dan longitude tidak valid.");
                return;
              }
              if (!Number.isInteger(radius) || radius < 10 || radius > 500) {
                setFormError("Radius harus 10–500 meter.");
                return;
              }
              if (editingCheckpoint && !checkpointForm.change_reason.trim() && (
                checkpointForm.qr_token || checkpointForm.verification_method !== (editingCheckpoint.verification_method ?? "qr_gps")
                || checkpointForm.requires_scan_photo !== (editingCheckpoint.requires_scan_photo ?? false)
                || (checkpointForm.latitude.trim() ? latitude : null) !== editingCheckpoint.latitude
                || (checkpointForm.longitude.trim() ? longitude : null) !== editingCheckpoint.longitude
                || checkpointForm.indoor_reference.trim() !== (editingCheckpoint.indoor_reference ?? "")
                || radius !== editingCheckpoint.geofence_radius_meters
              )) {
                setFormError("Isi alasan perubahan verifikasi, lokasi, atau label.");
                return;
              }
              createCheckpoint.mutate(checkpointForm);
            }}>Simpan Checkpoint</Button>}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={assignmentDialogOpen} onOpenChange={setAssignmentDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Tugaskan Rute ke Petugas Sekuriti</DialogTitle>
            <DialogDescription>Pilih rute dan tanggal tugas. Daftar petugas mengikuti jadwal sekuriti yang sudah diterbitkan untuk lokasi rute tersebut.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Rute</span>
              <Select value={assignmentForm.route_id} onChange={(event) => setAssignmentForm((current) => ({ ...current, route_id: event.target.value, employee_id: "" }))}>
                <option value="">Pilih rute</option>
                {readyRoutes.map((route) => <option key={route.id} value={route.id}>{route.name}</option>)}
              </Select>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Tanggal tugas</span>
              <Input type="date" value={assignmentForm.duty_date} onChange={(event) => setAssignmentForm((current) => ({ ...current, duty_date: event.target.value, employee_id: "" }))} />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Petugas sekuriti terjadwal</span>
              <Select value={assignmentForm.employee_id} disabled={!assignmentRoute || !assignmentForm.duty_date} onChange={(event) => setAssignmentForm((current) => ({ ...current, employee_id: event.target.value }))}>
                <option value="">Pilih petugas</option>
                {securitySchedule.map((item) => (
                  <option key={item.employee_id} value={item.employee_id}>
                    {item.full_name} ({item.employee_number}) · {item.shift_name} {item.start_time.slice(0, 5)}–{item.end_time.slice(0, 5)}
                  </option>
                ))}
              </Select>
            </label>
              {assignmentRoute && assignmentForm.duty_date && !scheduleQuery.isLoading && securitySchedule.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  Belum ada petugas sekuriti terjadwal untuk lokasi dan tanggal ini. Periksa jadwal di menu Penjadwalan Shift.
                </p>
              ) : null}
            {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setAssignmentDialogOpen(false)}>Batal</Button>
            <Button disabled={createAssignment.isPending} onClick={() => {
              if (!assignmentForm.route_id || !assignmentForm.employee_id || !assignmentForm.duty_date) {
                setFormError("Rute, Security, dan tanggal wajib diisi.");
                return;
              }
              createAssignment.mutate(assignmentForm);
            }}>Simpan Penugasan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={Boolean(reviewAssignment)} onOpenChange={(open) => { if (!open && !finalize.isPending) setReviewAssignment(null); }}>
        <DialogContent>
          <DialogTitle>Tinjau hasil patroli</DialogTitle>
          <DialogDescription>{reviewAssignment?.route_name} · {reviewAssignment?.employee_name} · {reviewAssignment?.duty_date}</DialogDescription>
          {Boolean(reviewAssignment?.reassignment_history?.length) && <section className="space-y-2 text-sm">
            <h3 className="font-semibold">Riwayat pergantian petugas</h3>
            <ul className="max-h-32 space-y-2 overflow-auto">
              {reviewAssignment?.reassignment_history.map((change) => <li key={change.changed_at}>
                {change.previous_employee_name ?? "Belum ditugaskan"} → {change.employee_name} · {formatDateTime(change.changed_at)}
                <span className="block text-muted-foreground">{change.reason}</span>
              </li>)}
            </ul>
          </section>}
          {progress.isPending && <p className="text-sm">Memuat progres…</p>}
          {progress.isError && <p role="alert" className="text-sm text-destructive">{progress.error.message}</p>}
          {progress.data && <>
            <p className="text-sm">{points.filter((point) => point.status === "scanned").length} dipindai ·{" "}
              {points.filter((point) => point.status === "skipped").length} terlewat · {missingCount} belum dikunjungi</p>
            <ol className="max-h-64 space-y-2 overflow-auto text-sm">
              {points.map((point) => <li key={point.id} className="border-b pb-2">
                <span className="font-medium">{point.position + 1}. {point.name}</span>
                <span className="block text-muted-foreground">
                  {point.status === "scanned" ? "Sudah dipindai" : point.status === "missing" ? "Belum dikunjungi" : `Terlewat · ${({
                    not_scanned: "Tidak dipindai", access_blocked: "Akses tertutup", technical: "Kendala teknis atau QR rusak", safety: "Keselamatan", other: "Lainnya",
                  } as Record<string, string>)[point.reason ?? ""] ?? "Alasan tercatat"}`}
                  {point.note && ` · ${point.note}`}
                </span>
              </li>)}
            </ol>
            {progress.data.finalized_at ? <p className="text-sm">Difinalisasi {formatDateTime(progress.data.finalized_at)}</p>
              : <p className="text-sm">{missingCount > 0
                ? `${missingCount} checkpoint yang belum dikunjungi akan dicatat sebagai terlewat.`
                : "Semua checkpoint sudah memiliki hasil."}</p>}
          </>}
          {formError && <p role="alert" className="text-sm text-destructive">{formError}</p>}
          {progress.data && !progress.data.finalized_at && reviewAssignment?.employee_id && <DialogFooter>
            <Button disabled={finalize.isPending || progress.isFetching} onClick={() => {
              if (progress.data && reviewAssignment) finalize.mutate({ id: reviewAssignment.id, token: progress.data.preview_token });
            }}>Selesaikan Putaran</Button>
          </DialogFooter>}
        </DialogContent>
      </Dialog>

      <Dialog open={skipAssignment !== null} onOpenChange={(open) => { if (!open) setSkipAssignment(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Tandai Checkpoint Terlewat</DialogTitle>
            <DialogDescription>Pilih checkpoint yang terlewat dan catat alasannya untuk peninjauan hasil patroli.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Checkpoint</span>
              <Select value={skipForm.checkpoint_id} onChange={(event) => setSkipForm((current) => ({ ...current, checkpoint_id: event.target.value }))}>
                <option value="">Pilih checkpoint</option>
                {points.filter((point) => point.status === "missing").map((point) => (
                  <option key={point.id} value={point.id}>{point.name}</option>
                ))}
              </Select>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Alasan</span>
              <Select value={skipForm.reason} onChange={(event) => setSkipForm((current) => ({ ...current, reason: event.target.value }))}>
                <option value="technical">Kendala teknis atau QR rusak</option>
                <option value="not_scanned">Tidak dipindai</option>
                <option value="access_blocked">Akses tertutup</option>
                <option value="safety">Keselamatan</option>
                <option value="other">Lainnya</option>
              </Select>
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Catatan</span>
              <Textarea value={skipForm.note} onChange={(event) => setSkipForm((current) => ({ ...current, note: event.target.value }))} />
            </label>
            {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setSkipAssignment(null)}>Batal</Button>
            <Button disabled={createSkip.isPending} onClick={() => {
              if (!skipAssignment || !skipForm.checkpoint_id) {
                setFormError("Pilih checkpoint terlebih dahulu.");
                return;
              }
              createSkip.mutate({ ...skipForm, route_assignment_id: skipAssignment.id });
            }}>Simpan Catatan</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
