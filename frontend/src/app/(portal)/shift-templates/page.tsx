"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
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
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Paginated, Shift } from "@/lib/api/types";
import { cn, formatNumber } from "@/lib/utils";

type ShiftForm = {
  code: string;
  name: string;
  start_time: string;
  end_time: string;
  break_duration_minutes: string;
  grace_period_minutes: string;
  status: "active" | "inactive" | "archived";
};

const EMPTY_FORM: ShiftForm = {
  code: "",
  name: "",
  start_time: "07:00",
  end_time: "15:00",
  break_duration_minutes: "60",
  grace_period_minutes: "15",
  status: "active",
};

const TONES = [
  "bg-[#E7EAFF] text-[#155EEF]",
  "bg-[#FEF3C7] text-[#92400E]",
  "bg-[#EDE9FE] text-[#5B21B6]",
  "bg-[#DCFCE7] text-[#166534]",
];

function timeToMinutes(value: string): number {
  const [hour, minute] = value.split(":").map(Number);
  return hour * 60 + minute;
}

function durationLabel(shift: Pick<Shift, "start_time" | "end_time" | "break_duration_minutes">) {
  let span = timeToMinutes(shift.end_time) - timeToMinutes(shift.start_time);
  if (span <= 0) span += 24 * 60;
  const worked = Math.max(0, span - shift.break_duration_minutes);
  const hours = Math.floor(worked / 60);
  const minutes = worked % 60;
  return minutes ? `${hours} jam ${minutes} menit` : `${hours} jam`;
}

function crossesMidnight(start: string, end: string) {
  return timeToMinutes(end) <= timeToMinutes(start);
}

function errorMessage(error: unknown) {
  return error instanceof ApiError ? error.message : "Operasi shift gagal.";
}

export default function ShiftTemplatesPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Shift | null>(null);
  const [form, setForm] = useState<ShiftForm>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const shiftsQuery = useQuery({
    queryKey: ["shifts", search],
    queryFn: () => api.get<Paginated<Shift>>(endpoints.shifts.list, {
      params: { page: 1, page_size: 100, ...(search ? { search } : {}) },
    }),
  });

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["shifts"] });

  const saveShift = useMutation({
    mutationFn: () => {
      const payload = {
        code: form.code.trim().toUpperCase(),
        name: form.name.trim(),
        start_time: form.start_time,
        end_time: form.end_time,
        crosses_midnight: crossesMidnight(form.start_time, form.end_time),
        break_duration_minutes: Number(form.break_duration_minutes),
        grace_period_minutes: Number(form.grace_period_minutes),
        status: form.status,
      };
      return editing
        ? api.patch<Shift>(endpoints.shifts.detail(editing.id), payload)
        : api.post<Shift>(endpoints.shifts.create, payload);
    },
    onSuccess: () => {
      invalidate();
      setDialogOpen(false);
      setEditing(null);
      setForm(EMPTY_FORM);
      setFormError(null);
      toast({ title: "Shift tersimpan", variant: "success" });
    },
    onError: (error) => setFormError(errorMessage(error)),
  });

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setFormError(null);
    setDialogOpen(true);
  }

  function openEdit(shift: Shift) {
    setEditing(shift);
    setForm({
      code: shift.code,
      name: shift.name,
      start_time: shift.start_time.slice(0, 5),
      end_time: shift.end_time.slice(0, 5),
      break_duration_minutes: String(shift.break_duration_minutes),
      grace_period_minutes: String(shift.grace_period_minutes),
      status: shift.status as ShiftForm["status"],
    });
    setFormError(null);
    setDialogOpen(true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.code.trim() || !form.name.trim()) {
      setFormError("Kode dan nama shift wajib diisi.");
      return;
    }
    saveShift.mutate();
  }

  const shifts = shiftsQuery.data?.items ?? [];

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Shift"
        description="Buat dan kelola shift aktif sebelum menyusun jadwal serta matrix shift."
        actions={
          <Button onClick={openCreate}>
            <Plus aria-hidden="true" /> Buat Shift
          </Button>
        }
      />

      <section
        aria-label="Pencarian dan pembuatan shift"
        className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="relative w-full max-w-md">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500"
          />
          <Input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Cari nama atau kode shift..."
            aria-label="Cari shift"
            className="pl-9"
          />
        </div>
        <p className="text-xs text-muted-foreground">
          Total {formatNumber(shiftsQuery.data?.total ?? 0)} shift dalam cakupan Anda
        </p>
      </section>

      {shiftsQuery.isPending ? (
        <LoadingBlock label="Memuat shift..." />
      ) : shiftsQuery.isError ? (
        <EmptyState kind="error" title="Shift tidak dapat dimuat" description={errorMessage(shiftsQuery.error)} />
      ) : shifts.length ? (
        <section aria-label="Daftar shift" className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
          {shifts.map((shift, index) => (
            <Card key={shift.id} className="border-slate-200 p-5 shadow-sm">
              <CardContent className="flex flex-col gap-4 p-0">
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <span
                      aria-hidden="true"
                      className={cn(
                        "flex size-10 shrink-0 items-center justify-center rounded-md font-semibold",
                        TONES[index % TONES.length],
                      )}
                    >
                      {shift.code}
                    </span>
                    <div className="min-w-0">
                      <h2 className="truncate text-base font-semibold text-slate-900">{shift.name}</h2>
                      <p className="font-mono text-xs text-slate-500">
                        {shift.start_time.slice(0, 5)} – {shift.end_time.slice(0, 5)} WIB
                      </p>
                    </div>
                  </div>
                  <Badge variant={shift.status === "active" ? "success" : "secondary"}>
                    {shift.status === "active" ? "Aktif" : shift.status}
                  </Badge>
                </div>

                <dl className="grid grid-cols-2 gap-2 border-t border-slate-200/70 pt-3 text-sm">
                  <div>
                    <dt className="text-xs text-slate-500">Durasi kerja</dt>
                    <dd className="font-medium tabular-nums">{durationLabel(shift)}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-slate-500">Toleransi telat</dt>
                    <dd className="font-medium tabular-nums">{shift.grace_period_minutes} menit</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-slate-500">Istirahat</dt>
                    <dd className="font-medium tabular-nums">{shift.break_duration_minutes} menit</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-slate-500">Karyawan</dt>
                    <dd className="font-medium tabular-nums text-blue-700">
                      {formatNumber(shift.assigned_employee_count)} orang
                    </dd>
                  </div>
                </dl>

                <footer className="flex items-center justify-end gap-2 border-t border-slate-200/70 pt-3">
                  <Button size="sm" variant="outline" onClick={() => openEdit(shift)}>
                    Ubah
                  </Button>
                </footer>
              </CardContent>
            </Card>
          ))}
        </section>
      ) : (
        <EmptyState
          title={search ? "Tidak ada shift yang cocok" : "Belum ada shift"}
          description="Buat shift terlebih dahulu sebelum mengisi jadwal atau matrix shift."
          action={
            search ? (
              <Button variant="outline" size="sm" onClick={() => setSearch("")}>Hapus pencarian</Button>
            ) : (
              <Button size="sm" onClick={openCreate}>Buat Shift</Button>
            )
          }
        />
      )}

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{editing ? "Ubah Shift" : "Buat Shift"}</DialogTitle>
            <DialogDescription>
              Shift disimpan ke backend dan langsung tersedia untuk matrix jadwal.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={submit} className="flex flex-col gap-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1">
                <span className="text-sm font-medium">Kode</span>
                <Input value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} placeholder="P" />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-sm font-medium">Nama shift</span>
                <Input value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="Shift Pagi" />
              </label>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1">
                <span className="text-sm font-medium">Jam masuk</span>
                <Input type="time" value={form.start_time} onChange={(event) => setForm({ ...form, start_time: event.target.value })} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-sm font-medium">Jam pulang</span>
                <Input type="time" value={form.end_time} onChange={(event) => setForm({ ...form, end_time: event.target.value })} />
              </label>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1">
                <span className="text-sm font-medium">Istirahat (menit)</span>
                <Input type="number" min={0} value={form.break_duration_minutes} onChange={(event) => setForm({ ...form, break_duration_minutes: event.target.value })} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-sm font-medium">Toleransi telat (menit)</span>
                <Input type="number" min={0} value={form.grace_period_minutes} onChange={(event) => setForm({ ...form, grace_period_minutes: event.target.value })} />
              </label>
            </div>
            <label className="flex flex-col gap-1">
              <span className="text-sm font-medium">Status</span>
              <Select value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value as ShiftForm["status"] })}>
                <option value="active">Aktif</option>
                <option value="inactive">Nonaktif</option>
                <option value="archived">Arsip</option>
              </Select>
            </label>
            {crossesMidnight(form.start_time, form.end_time) ? (
              <p className="text-xs text-muted-foreground">Shift akan ditandai melewati tengah malam.</p>
            ) : null}
            {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>Batal</Button>
              <Button type="submit" disabled={saveShift.isPending}>
                {saveShift.isPending ? "Menyimpan..." : "Simpan Shift"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
