"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { type FormEvent, useState } from "react";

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
import { EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type {
  AttendancePolicy,
  Office,
  Paginated,
} from "@/lib/api/types";

type FormValues = {
  code: string;
  name: string;
  office_id: string;
  geofence_radius_meters: string;
  outside_geofence_action: "review" | "reject";
  effective_from: string;
  effective_until: string;
  geofence_required: boolean;
  biometric_required: boolean;
  allow_offline_submission: boolean;
  status: "active" | "inactive" | "archived";
};

const today = () => new Date().toISOString().slice(0, 10);
const plusYear = () => {
  const date = new Date();
  date.setFullYear(date.getFullYear() + 1);
  return date.toISOString().slice(0, 10);
};

const EMPTY_FORM: FormValues = {
  code: "",
  name: "",
  office_id: "",
  geofence_radius_meters: "100",
  outside_geofence_action: "review",
  effective_from: today(),
  effective_until: plusYear(),
  geofence_required: true,
  biometric_required: false,
  allow_offline_submission: true,
  status: "active",
};

export default function AttendancePoliciesPage() {
  const { session } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const isSuperAdmin = Boolean(session?.permissions.is_super_admin);
  const organizationId = session?.permissions.organization_id ?? "";
  const [officeFilter, setOfficeFilter] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<AttendancePolicy | null>(null);
  const [form, setForm] = useState<FormValues>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const officesQuery = useQuery({
    queryKey: ["offices", "policy-options"],
    queryFn: () => api.get<Paginated<Office>>(endpoints.offices.list, {
      params: { page_size: 100 },
    }),
  });

  const policiesQuery = useQuery({
    queryKey: ["attendance-policies", officeFilter],
    queryFn: () => api.get<Paginated<AttendancePolicy>>(endpoints.attendancePolicies.list, {
      params: {
        page: 1,
        page_size: 100,
        ...(isSuperAdmin && organizationId ? { organization_id: organizationId } : {}),
      },
    }),
  });

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: ["attendance-policies"] });

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = {
        code: form.code.trim().toUpperCase(),
        name: form.name.trim(),
        office_id: form.office_id || null,
        geofence_radius_meters: Number(form.geofence_radius_meters),
        outside_geofence_action: form.outside_geofence_action,
        effective_from: form.effective_from,
        effective_until: form.effective_until,
        geofence_required: form.geofence_required,
        biometric_required: form.biometric_required,
        liveness_required: false,
        allow_offline_submission: form.allow_offline_submission,
        status: form.status,
      };
      return editing
        ? api.patch<AttendancePolicy>(endpoints.attendancePolicies.detail(editing.id), payload)
        : api.post<AttendancePolicy>(endpoints.attendancePolicies.create, payload, {
            params: organizationId ? { organization_id: organizationId } : undefined,
          });
    },
    onSuccess: () => {
      invalidate();
      setDialogOpen(false);
      setEditing(null);
      setForm(EMPTY_FORM);
      setFormError(null);
      toast({ title: "Kebijakan absensi tersimpan", variant: "success" });
    },
    onError: (error) => setFormError((error as Error).message),
  });

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setDialogOpen(true);
  }

  function openEdit(policy: AttendancePolicy) {
    setEditing(policy);
    setForm({
      code: policy.code,
      name: policy.name,
      office_id: policy.office_id ?? "",
      geofence_radius_meters: String(policy.geofence_radius_meters),
      outside_geofence_action: policy.outside_geofence_action ?? "review",
      effective_from: policy.effective_from,
      effective_until: policy.effective_until,
      geofence_required: policy.geofence_required,
      biometric_required: policy.biometric_required,
      allow_offline_submission: policy.allow_offline_submission,
      status: policy.status as FormValues["status"],
    });
    setFormError(null);
    setDialogOpen(true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.code.trim() || !form.name.trim()) {
      setFormError("Kode dan nama wajib diisi.");
      return;
    }
    saveMutation.mutate();
  }

  const policies = (policiesQuery.data?.items ?? []).filter((policy) =>
    !officeFilter
      || (officeFilter === "org-wide"
        ? !policy.office_id
        : !policy.office_id || policy.office_id === officeFilter),
  );

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Kebijakan Absensi"
        description="Atur aturan geofence, biometrik, dan masa berlaku absensi per site atau untuk seluruh organisasi."
        actions={
          <Button onClick={openCreate}>
            <Plus aria-hidden="true" /> Buat Kebijakan
          </Button>
        }
      />

      <Card className="border-slate-200 shadow-sm">
        <CardContent className="p-4">
          <Select
            aria-label="Filter site kebijakan"
            value={officeFilter}
            onChange={(event) => setOfficeFilter(event.target.value)}
            className="w-full sm:w-64"
          >
            <option value="">Semua site</option>
            <option value="org-wide">Kebijakan organisasi (semua site)</option>
            {(officesQuery.data?.items ?? []).map((office) => (
              <option key={office.id} value={office.id}>{office.name}</option>
            ))}
          </Select>
        </CardContent>
      </Card>

      {policiesQuery.isPending ? <LoadingBlock label="Memuat kebijakan..." /> : null}
      {policiesQuery.isError ? (
        <EmptyState kind="error" title="Kebijakan gagal dimuat" />
      ) : null}

      {policiesQuery.data && policies.length ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {policies.map((policy) => (
            <Card key={policy.id} className="border-slate-200 shadow-sm">
              <CardContent className="flex flex-col gap-3 p-5">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-900">{policy.name}</p>
                    <p className="font-mono text-xs text-slate-500">{policy.code}</p>
                  </div>
                  <Badge variant={policy.status === "active" ? "success" : "secondary"}>
                    {policy.status === "active" ? "Aktif" : policy.status}
                  </Badge>
                </div>
                <p className="text-sm text-slate-600">
                  {policy.office_name ?? "Semua site dalam organisasi"}
                </p>
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div>
                    <p className="text-xs text-slate-500">Radius geofence</p>
                    <p className="font-medium tabular-nums">{policy.geofence_radius_meters} m</p>
                    <p className="text-xs text-muted-foreground">{policy.outside_geofence_action === "reject" ? "Luar radius ditolak" : "Luar radius perlu review"}</p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Biometrik</p>
                    <p className="font-medium">
                      {policy.biometric_required ? "Wajib" : "Tidak wajib"}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Mulai</p>
                    <p className="font-medium tabular-nums">{policy.effective_from}</p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Berakhir</p>
                    <p className="font-medium tabular-nums">{policy.effective_until}</p>
                  </div>
                </div>
                <div className="flex justify-end border-t border-slate-200/70 pt-3">
                  <Button size="sm" variant="outline" onClick={() => openEdit(policy)}>
                    Ubah
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : policiesQuery.data ? (
        <EmptyState
          title="Belum ada kebijakan"
          description="Buat kebijakan agar karyawan bisa memulai sesi absensi."
          action={<Button size="sm" onClick={openCreate}>Buat Kebijakan</Button>}
        />
      ) : null}

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing ? "Ubah Kebijakan Absensi" : "Buat Kebijakan Absensi"}</DialogTitle>
            <DialogDescription>
              Kebijakan organisasi dipakai untuk site yang belum punya kebijakan khusus.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={submit} className="flex flex-col gap-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1 text-sm font-medium">
                Kode
                <Input value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} />
              </label>
              <label className="flex flex-col gap-1 text-sm font-medium">
                Nama
                <Input value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
              </label>
            </div>
            <label className="flex flex-col gap-1 text-sm font-medium">
              Site
              <Select
                value={form.office_id}
                onChange={(event) => setForm({ ...form, office_id: event.target.value })}
              >
                <option value="">Semua site (level organisasi)</option>
                {(officesQuery.data?.items ?? []).map((office) => (
                  <option key={office.id} value={office.id}>{office.name}</option>
                ))}
              </Select>
            </label>
            <label className="flex flex-col gap-1 text-sm font-medium">
              Absen masuk di luar radius
              <Select value={form.outside_geofence_action} onChange={(event) => setForm({
                ...form, outside_geofence_action: event.target.value === "reject" ? "reject" : "review",
              })}>
                <option value="review">Ajukan review</option>
                <option value="reject">Tolak langsung</option>
              </Select>
            </label>
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="flex flex-col gap-1 text-sm font-medium">
                Radius (m)
                <Input
                  type="number"
                  min={1}
                  value={form.geofence_radius_meters}
                  onChange={(event) => setForm({ ...form, geofence_radius_meters: event.target.value })}
                />
              </label>
              <label className="flex flex-col gap-1 text-sm font-medium">
                Mulai
                <Input
                  type="date"
                  value={form.effective_from}
                  onChange={(event) => setForm({ ...form, effective_from: event.target.value })}
                />
              </label>
              <label className="flex flex-col gap-1 text-sm font-medium">
                Berakhir
                <Input
                  type="date"
                  value={form.effective_until}
                  onChange={(event) => setForm({ ...form, effective_until: event.target.value })}
                />
              </label>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={form.geofence_required}
                  onChange={(event) => setForm({ ...form, geofence_required: event.target.checked })}
                />
                Geofence wajib
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={form.biometric_required}
                  onChange={(event) => setForm({ ...form, biometric_required: event.target.checked })}
                />
                Biometrik wajib
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={form.allow_offline_submission}
                  onChange={(event) => setForm({ ...form, allow_offline_submission: event.target.checked })}
                />
                Absen offline
              </label>
            </div>
            <label className="flex flex-col gap-1 text-sm font-medium">
              Status
              <Select
                value={form.status}
                onChange={(event) => setForm({ ...form, status: event.target.value as FormValues["status"] })}
              >
                <option value="active">Aktif</option>
                <option value="inactive">Nonaktif</option>
                <option value="archived">Arsip</option>
              </Select>
            </label>
            {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>Batal</Button>
              <Button type="submit" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Menyimpan..." : "Simpan Kebijakan"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
