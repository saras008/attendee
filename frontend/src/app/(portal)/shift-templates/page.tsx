"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Copy,
  Pencil,
  Plus,
  Search,
} from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useEffect, useMemo, useState } from "react";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { FormField } from "@/components/shared/form-field";
import { PageHeader } from "@/components/shared/page-header";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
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
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useSession } from "@/hooks/use-session";
import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type {
  Organization,
  Paginated,
  Shift,
  ShiftDetail,
} from "@/lib/api/types";
import { formatNumber } from "@/lib/utils";

type ShiftStatus = "active" | "inactive" | "archived";
type GraceMode = "inherit" | "custom";
type SortKey = "code" | "name" | "start_time";
type SortDir = "asc" | "desc";
type StatusFilter = "active,inactive" | "active" | "inactive" | "archived" | "all";
type DialogMode = "create" | "duplicate" | null;

type ShiftForm = {
  code: string;
  name: string;
  start_time: string;
  end_time: string;
  break_duration_minutes: string;
  grace_mode: GraceMode;
  grace_period_minutes: string;
  status: ShiftStatus;
};

type FormErrors = Partial<
  Record<"code" | "name" | "times" | "break_duration_minutes" | "grace_period_minutes", string>
>;

const READ_ROLES = [
  "super_admin",
  "hr_admin",
  "office_admin",
  "supervisor",
  "auditor",
  "squad_leader",
  "bujp_admin",
  "korlap",
];
const WRITE_ROLES = ["super_admin", "hr_admin"];
const PAGE_SIZES = [10, 25, 50, 100];
const CODE_PATTERN = /^[A-Z0-9_-]+$/;

const STATUS_LABELS: Record<ShiftStatus, string> = {
  active: "Aktif",
  inactive: "Nonaktif",
  archived: "Arsip",
};

const STATUS_BADGE: Record<ShiftStatus, "success" | "secondary" | "warning"> = {
  active: "success",
  inactive: "secondary",
  archived: "warning",
};

const REFERENCE_LABELS: Record<string, string> = {
  attendance: "Catatan absensi",
  schedule: "Jadwal/matrix shift",
  assignment: "Penugasan shift langsung",
  rotation: "Rotasi shift",
  roster: "Roster",
  bko: "BKO",
  patrol: "Patroli",
  cleaning: "Pola cleaning",
  staffing: "Target staffing",
};

const EMPTY_FORM: ShiftForm = {
  code: "",
  name: "",
  start_time: "07:00",
  end_time: "15:00",
  break_duration_minutes: "60",
  grace_mode: "inherit",
  grace_period_minutes: "0",
  status: "active",
};

function formatTime(value: string): string {
  return value.slice(0, 5);
}

function timeToMinutes(value: string): number {
  const [hour, minute] = value.split(":").map(Number);
  return (hour || 0) * 60 + (minute || 0);
}

function shiftSpanMinutes(start: string, end: string): number {
  const span = (timeToMinutes(end) - timeToMinutes(start) + 24 * 60) % (24 * 60);
  return span || 24 * 60;
}

function crossesMidnight(start: string, end: string): boolean {
  return timeToMinutes(end) <= timeToMinutes(start);
}

function isFullDayShift(start: string, end: string): boolean {
  return formatTime(start) === formatTime(end);
}

function durationLabel(shift: Pick<Shift, "start_time" | "end_time" | "break_duration_minutes">): string {
  const span = shiftSpanMinutes(shift.start_time, shift.end_time);
  const worked = Math.max(0, span - shift.break_duration_minutes);
  const hours = Math.floor(worked / 60);
  const minutes = worked % 60;
  return minutes ? `${hours} jam ${minutes} menit` : `${hours} jam`;
}

function timeNote(shift: Pick<Shift, "start_time" | "end_time" | "crosses_midnight">): string | null {
  if (isFullDayShift(shift.start_time, shift.end_time)) return "Shift 24 jam";
  if (shift.crosses_midnight) return "Melewati tengah malam";
  return null;
}

function toleranceLabel(shift: Pick<Shift, "inherit_grace" | "grace_period_minutes">): string {
  return shift.inherit_grace ? "Ikuti kebijakan" : `${shift.grace_period_minutes} menit`;
}

function formFromShift(shift: Shift): ShiftForm {
  return {
    code: shift.code,
    name: shift.name,
    start_time: formatTime(shift.start_time),
    end_time: formatTime(shift.end_time),
    break_duration_minutes: String(shift.break_duration_minutes),
    grace_mode: shift.inherit_grace === false ? "custom" : "inherit",
    grace_period_minutes: String(shift.grace_period_minutes ?? 0),
    status: (shift.status as ShiftStatus) || "active",
  };
}

function duplicateForm(shift: Shift): ShiftForm {
  return { ...formFromShift(shift), code: "", status: "active" };
}

function mapShiftError(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  const lower = message.toLowerCase();
  if (lower.includes("code already exists")) {
    return "Kode template sudah digunakan di lokasi ini.";
  }
  if (
    lower.includes("referenced by operational data") ||
    lower.includes("only name and status") ||
    lower.includes("referenced by attendance")
  ) {
    return "Template shift sudah dipakai data operasional. Hanya nama dan status yang dapat diubah.";
  }
  if (lower.includes("archived shift templates") || lower.includes("cannot start as archived")) {
    return "Template yang diarsipkan tidak dapat diaktifkan kembali.";
  }
  if (lower.includes("break duration")) {
    return "Istirahat harus lebih singkat dari durasi shift.";
  }
  if (lower.includes("grace period")) {
    return "Toleransi tidak boleh melebihi durasi shift.";
  }
  if (lower.includes("crosses_midnight")) {
    return "Penanda melewati tengah malam tidak sesuai dengan jam shift.";
  }
  if (
    (error instanceof ApiError && error.status === 403) ||
    lower.includes("forbidden") ||
    lower.includes("not allowed") ||
    lower.includes("read-only") ||
    lower.includes("management permission")
  ) {
    return "Anda tidak memiliki hak untuk melakukan tindakan ini.";
  }
  if ((error instanceof ApiError && error.status === 404) || lower.includes("not found")) {
    return "Template shift tidak ditemukan.";
  }
  if (error instanceof ApiError && error.status === 409) {
    return "Perubahan bentrok dengan data yang sudah ada.";
  }
  return "Terjadi kesalahan. Silakan coba lagi.";
}

function validateForm(form: ShiftForm): { errors: FormErrors; normalizedCode: string; normalizedName: string } {
  const errors: FormErrors = {};
  const normalizedCode = form.code.trim().toUpperCase();
  const normalizedName = form.name.trim();

  if (!normalizedCode) {
    errors.code = "Kode wajib diisi.";
  } else if (normalizedCode.length > 50) {
    errors.code = "Kode maksimal 50 karakter.";
  } else if (!CODE_PATTERN.test(normalizedCode)) {
    errors.code = "Gunakan hanya huruf A-Z, angka, tanda hubung (-), atau garis bawah (_).";
  }

  if (!normalizedName) {
    errors.name = "Nama template wajib diisi.";
  } else if (normalizedName.length > 150) {
    errors.name = "Nama maksimal 150 karakter.";
  }

  if (!form.start_time || !form.end_time) {
    errors.times = "Jam mulai dan jam selesai wajib diisi.";
  }

  const span = shiftSpanMinutes(form.start_time || "00:00", form.end_time || "00:00");
  const breakValue = form.break_duration_minutes.trim();
  const breakMinutes = Number(breakValue);
  if (!breakValue) {
    errors.break_duration_minutes = "Istirahat wajib diisi.";
  } else if (!Number.isInteger(breakMinutes) || breakMinutes < 0) {
    errors.break_duration_minutes = "Istirahat harus berupa menit 0 atau lebih.";
  } else if (breakMinutes >= span) {
    errors.break_duration_minutes = `Istirahat harus lebih singkat dari durasi shift (maksimal ${span - 1} menit).`;
  }

  if (form.grace_mode === "custom") {
    const graceValue = form.grace_period_minutes.trim();
    const graceMinutes = Number(graceValue);
    if (!graceValue) {
      errors.grace_period_minutes = "Toleransi wajib diisi.";
    } else if (!Number.isInteger(graceMinutes) || graceMinutes < 0) {
      errors.grace_period_minutes = "Toleransi harus berupa menit 0 atau lebih.";
    } else if (graceMinutes > span) {
      errors.grace_period_minutes = `Toleransi tidak boleh melebihi durasi shift (maksimal ${span} menit).`;
    }
  }

  return { errors, normalizedCode, normalizedName };
}

function ShiftFormFields({
  form,
  setForm,
  errors,
  locked,
  disabled,
  archived,
  isCreate = false,
}: {
  form: ShiftForm;
  setForm: (next: ShiftForm) => void;
  errors: FormErrors;
  locked: boolean;
  disabled: boolean;
  archived: boolean;
  isCreate?: boolean;
}) {
  const timingDisabled = locked || disabled;
  const fullDay = Boolean(
    form.start_time && form.end_time && isFullDayShift(form.start_time, form.end_time),
  );
  const crosses = Boolean(
    form.start_time && form.end_time && crossesMidnight(form.start_time, form.end_time),
  );

  return (
    <>
      <div className="grid gap-3 sm:grid-cols-2">
        <FormField label="Kode" htmlFor="shift-code" error={errors.code} required>
          <Input
            id="shift-code"
            value={form.code}
            onChange={(event) => setForm({ ...form, code: event.target.value.toUpperCase() })}
            placeholder="PAGI"
            disabled={timingDisabled}
            aria-invalid={Boolean(errors.code)}
          />
        </FormField>
        <FormField label="Nama template" htmlFor="shift-name" error={errors.name} required>
          <Input
            id="shift-name"
            value={form.name}
            onChange={(event) => setForm({ ...form, name: event.target.value })}
            placeholder="Template shift pagi"
            disabled={disabled}
            aria-invalid={Boolean(errors.name)}
          />
        </FormField>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <FormField label="Jam mulai" htmlFor="shift-start" error={errors.times}>
          <Input
            id="shift-start"
            type="time"
            value={form.start_time}
            onChange={(event) => setForm({ ...form, start_time: event.target.value })}
            disabled={timingDisabled}
          />
        </FormField>
        <FormField label="Jam selesai" htmlFor="shift-end">
          <Input
            id="shift-end"
            type="time"
            value={form.end_time}
            onChange={(event) => setForm({ ...form, end_time: event.target.value })}
            disabled={timingDisabled}
          />
        </FormField>
      </div>
      <p className="text-xs text-muted-foreground">Jam mengikuti zona waktu lokasi operasional.</p>
      {fullDay ? (
        <Alert variant="info">
          <span>
            <strong>Shift 24 jam.</strong> Jam mulai dan jam selesai sama; durasi dihitung 24 jam.
          </span>
        </Alert>
      ) : crosses ? (
        <Alert variant="info">
          <span>Template ini melewati tengah malam.</span>
        </Alert>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2">
        <FormField
          label="Istirahat (menit)"
          htmlFor="shift-break"
          error={errors.break_duration_minutes}
        >
          <Input
            id="shift-break"
            type="number"
            min={0}
            value={form.break_duration_minutes}
            onChange={(event) => setForm({ ...form, break_duration_minutes: event.target.value })}
            disabled={timingDisabled}
            aria-invalid={Boolean(errors.break_duration_minutes)}
          />
        </FormField>
      </div>

      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Toleransi keterlambatan</legend>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="radio"
            name="grace_mode"
            value="inherit"
            checked={form.grace_mode === "inherit"}
            onChange={() => setForm({ ...form, grace_mode: "inherit" })}
            disabled={timingDisabled}
          />
          Ikuti kebijakan absensi
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="radio"
            name="grace_mode"
            value="custom"
            checked={form.grace_mode === "custom"}
            onChange={() => setForm({ ...form, grace_mode: "custom" })}
            disabled={timingDisabled}
          />
          Toleransi khusus
        </label>
        {form.grace_mode === "custom" ? (
          <FormField
            label="Toleransi khusus (menit)"
            htmlFor="shift-grace"
            error={errors.grace_period_minutes}
          >
            <Input
              id="shift-grace"
              type="number"
              min={0}
              value={form.grace_period_minutes}
              onChange={(event) => setForm({ ...form, grace_period_minutes: event.target.value })}
              disabled={timingDisabled}
              aria-invalid={Boolean(errors.grace_period_minutes)}
            />
          </FormField>
        ) : (
          <p className="text-xs text-muted-foreground">
            Toleransi mengikuti kebijakan absensi yang berlaku.
          </p>
        )}
      </fieldset>

      {isCreate ? (
        <FormField label="Status" htmlFor="shift-status">
          <Select id="shift-status" value="active" disabled>
            <option value="active">Aktif</option>
          </Select>
        </FormField>
      ) : archived ? (
        <FormField label="Status" htmlFor="shift-status">
          <Select id="shift-status" value="archived" disabled>
            <option value="archived">Arsip</option>
          </Select>
        </FormField>
      ) : (
        <FormField label="Status" htmlFor="shift-status">
          <Select
            id="shift-status"
            value={form.status}
            onChange={(event) => setForm({ ...form, status: event.target.value as ShiftStatus })}
            disabled={disabled}
          >
            <option value="active">Aktif</option>
            <option value="inactive">Nonaktif</option>
          </Select>
        </FormField>
      )}
    </>
  );
}

export default function ShiftTemplatesPage() {
  return (
    <Suspense fallback={<LoadingBlock label="Memuat template shift..." />}>
      <ShiftTemplatesContent />
    </Suspense>
  );
}

function ShiftTemplatesContent() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { session } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const roles = session?.permissions.roles ?? [];
  const canRead = roles.some((role) => READ_ROLES.includes(role));
  const canWrite = roles.some((role) => WRITE_ROLES.includes(role));

  const authorizedOrgIds = useMemo(() => {
    if (!session) return [];
    const ids = session.permissions.organization_ids?.length
      ? session.permissions.organization_ids
      : [session.permissions.organization_id];
    return Array.from(new Set(ids.filter(Boolean)));
  }, [session]);
  const primaryOrgId = session?.permissions.organization_id ?? "";
  const queryOrgId = searchParams.get("organization_id");
  const defaultOrgId =
    queryOrgId && authorizedOrgIds.includes(queryOrgId) ? queryOrgId : primaryOrgId;
  const [selectedOrgId, setSelectedOrgId] = useState<string | null>(null);
  const effectiveOrgId = selectedOrgId ?? defaultOrgId;
  const hasMultipleOrgs = authorizedOrgIds.length > 1;

  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("active,inactive");
  const [sortBy, setSortBy] = useState<SortKey>("code");
  const [sortDir, setSortDir] = useState<SortDir>("asc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const [dialogMode, setDialogMode] = useState<DialogMode>(null);
  const [editing, setEditing] = useState<Shift | null>(null);
  const [form, setForm] = useState<ShiftForm>(EMPTY_FORM);
  const [initialForm, setInitialForm] = useState<ShiftForm>(EMPTY_FORM);
  const [errors, setErrors] = useState<FormErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [discardOpen, setDiscardOpen] = useState(false);
  const [pendingHref, setPendingHref] = useState<string | null>(null);
  const [archiveTarget, setArchiveTarget] = useState<Shift | null>(null);

  const formOpen = dialogMode !== null || editing !== null;
  const isDirty = formOpen && JSON.stringify(form) !== JSON.stringify(initialForm);

  useEffect(() => {
    if (!formOpen || !isDirty) return;
    const handler = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [formOpen, isDirty]);

  useEffect(() => {
    if (!formOpen || !isDirty) return;
    const handler = (event: MouseEvent) => {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      ) {
        return;
      }
      const target = event.target instanceof Element ? event.target : null;
      const anchor = target?.closest<HTMLAnchorElement>("a[href]");
      if (!anchor || anchor.target === "_blank" || anchor.hasAttribute("download")) return;
      const href = anchor.getAttribute("href");
      if (!href || href.startsWith("#") || href.startsWith("mailto:") || href.startsWith("tel:")) {
        return;
      }
      const url = new URL(anchor.href, window.location.href);
      if (url.origin !== window.location.origin) return;
      const next = `${url.pathname}${url.search}${url.hash}`;
      const current = `${window.location.pathname}${window.location.search}${window.location.hash}`;
      if (next === current) return;
      event.preventDefault();
      event.stopPropagation();
      setPendingHref(next);
      setDiscardOpen(true);
    };
    document.addEventListener("click", handler, true);
    return () => document.removeEventListener("click", handler, true);
  }, [formOpen, isDirty]);

  const organizationsQuery = useQuery({
    queryKey: ["organizations", "shift-templates"],
    queryFn: () =>
      api.get<Paginated<Organization>>(endpoints.organizations.list, {
        params: { page: 1, page_size: 100 },
      }),
    enabled: canRead && authorizedOrgIds.length > 0,
  });

  const [siteSearch, setSiteSearch] = useState("");
  const [selectedSite, setSelectedSite] = useState(searchParams.get("office_id") ?? "");
  const [owner, setOwner] = useState("");
  const sitesQuery = useQuery({
    queryKey: ["shift-sites", effectiveOrgId],
    enabled: Boolean(effectiveOrgId) && canRead,
    queryFn: () => api.get<Site[]>(endpoints.shifts.sites, { params: { organization_id: effectiveOrgId } }),
  });
  const sites = sitesQuery.data ?? [];
  const siteId = sites.length === 1 ? sites[0].id : sites.find(s => s.id === selectedSite)?.id ?? "";
  const siteName = (id: string) => sites.find(s => s.id === id)?.name ?? "—";
  const available = sites.filter(s => s.status === "active");
  const shiftsQuery = useQuery({
    queryKey: [
      "shifts",
      effectiveOrgId, siteId,
      page,
      pageSize,
      debouncedSearch,
      statusFilter,
      sortBy,
      sortDir,
    ],
    queryFn: () =>
      api.get<Paginated<Shift>>(endpoints.shifts.list, {
        params: {
          page,
          page_size: pageSize,
          organization_id: effectiveOrgId || undefined,
          office_id: siteId || undefined,
          status: statusFilter,
          search: debouncedSearch.trim() || undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
        },
      }),
    enabled: Boolean(effectiveOrgId) && canRead,
  });

  const detailQuery = useQuery({
    queryKey: ["shift-detail", editing?.id],
    queryFn: () => api.get<ShiftDetail>(endpoints.shifts.detail(editing!.id)),
    enabled: Boolean(editing?.id),
  });

  const references = detailQuery.data?.references ?? [];
  const hasReferences = references.length > 0;
  const detailLoading = Boolean(editing) && detailQuery.isPending;
  const detailError = Boolean(editing) && detailQuery.isError;
  const fieldsDisabled = detailLoading || detailError;
  const referenceLocked = Boolean(editing) && hasReferences;

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["shifts"] });
  };

  const saveMutation = useMutation({
    mutationFn: ({
      payload,
      editingId,
    }: {
      payload: Record<string, unknown>;
      editingId: string | null;
    }) =>
      editingId
        ? api.patch<Shift>(endpoints.shifts.detail(editingId), payload)
        : api.post<Shift>(endpoints.shifts.create, { ...payload, office_id: owner }, {
            params: { organization_id: effectiveOrgId },
          }),
    onSuccess: (_data, variables) => {
      invalidate();
      if (variables.editingId) {
        void queryClient.invalidateQueries({
          queryKey: ["shift-detail", variables.editingId],
        });
      }
      const wasEdit = Boolean(variables.editingId);
      closeForm();
      toast({
        title: wasEdit ? "Template shift diperbarui" : "Template shift tersimpan",
        variant: "success",
      });
    },
    onError: (error) => setFormError(mapShiftError(error)),
  });

  const archiveMutation = useMutation({
    mutationFn: (shift: Shift) =>
      api.patch<Shift>(endpoints.shifts.detail(shift.id), { status: "archived" }),
    onSuccess: () => {
      invalidate();
      setArchiveTarget(null);
      toast({ title: "Template shift diarsipkan", variant: "success" });
    },
    onError: (error) => {
      toast({
        title: "Gagal mengarsipkan template",
        description: mapShiftError(error),
        variant: "error",
      });
      setArchiveTarget(null);
    },
  });

  function closeForm() {
    setDialogMode(null);
    setEditing(null);
    setForm(EMPTY_FORM);
    setInitialForm(EMPTY_FORM);
    setErrors({});
    setFormError(null);
    setDiscardOpen(false);
    setPendingHref(null);
  }

  function requestClose() {
    setPendingHref(null);
    if (isDirty) {
      setDiscardOpen(true);
      return;
    }
    closeForm();
  }

  function confirmDiscard() {
    const href = pendingHref;
    closeForm();
    if (href) router.push(href);
  }

  function openCreate() {
    setOwner(siteId);
    if (!effectiveOrgId) {
      toast({
        title: "Pilih organisasi terlebih dahulu",
        description: "Template shift harus disimpan ke satu organisasi.",
        variant: "error",
      });
      return;
    }
    setEditing(null);
    setDialogMode("create");
    setForm(EMPTY_FORM);
    setInitialForm(EMPTY_FORM);
    setErrors({});
    setFormError(null);
  }

  function openDuplicate(shift: Shift) {
    setOwner(shift.office_id);
    if (!effectiveOrgId) {
      toast({
        title: "Pilih organisasi terlebih dahulu",
        description: "Template shift harus disimpan ke satu organisasi.",
        variant: "error",
      });
      return;
    }
    const duplicate = duplicateForm(shift);
    setEditing(null);
    setDialogMode("duplicate");
    setForm(duplicate);
    setInitialForm(duplicate);
    setErrors({});
    setFormError(null);
  }

  function openEdit(shift: Shift) {
    const nextForm = formFromShift(shift);
    setDialogMode(null);
    setEditing(shift);
    setForm(nextForm);
    setInitialForm(nextForm);
    setErrors({});
    setFormError(null);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing && !available.some(s => s.id === owner)) {
      setFormError("Pilih lokasi operasional aktif.");
      return;
    }
    if (!editing && !effectiveOrgId) {
      setFormError("Pilih organisasi terlebih dahulu.");
      return;
    }
    const { errors: nextErrors, normalizedCode, normalizedName } = validateForm(form);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) {
      setFormError("Periksa kembali isian yang ditandai.");
      return;
    }
    setFormError(null);

    const inheritGrace = form.grace_mode === "inherit";
    const breakMinutes = Number(form.break_duration_minutes);
    const graceMinutes = Number(form.grace_period_minutes) || 0;

    if (editing && referenceLocked) {
      saveMutation.mutate({
        payload: { name: normalizedName, status: form.status },
        editingId: editing.id,
      });
      return;
    }

    const payload: Record<string, unknown> = {
      code: normalizedCode,
      name: normalizedName,
      start_time: form.start_time,
      end_time: form.end_time,
      crosses_midnight: crossesMidnight(form.start_time, form.end_time),
      break_duration_minutes: breakMinutes,
      inherit_grace: inheritGrace,
      grace_period_minutes: graceMinutes,
      status: editing ? form.status : "active",
    };
    saveMutation.mutate({ payload, editingId: editing?.id ?? null });
  }

  function toggleSort(next: SortKey) {
    if (sortBy === next) {
      setSortDir((current) => (current === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(next);
      setSortDir("asc");
    }
    setPage(1);
  }

  function changeOrganization(value: string) {
    setSelectedSite("");
    setSiteSearch("");
    setSelectedOrgId(value);
    setPage(1);
    const params = new URLSearchParams(searchParams.toString());
    params.delete("office_id");
    if (value) params.set("organization_id", value);
    else params.delete("organization_id");
    const query = params.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
  }

  const shifts = shiftsQuery.data?.items ?? [];
  const orgItems = organizationsQuery.data?.items ?? [];
  const selectedOrgName =
    orgItems.find((org) => org.id === effectiveOrgId)?.name ??
    orgItems.find((org) => org.id === primaryOrgId)?.name ??
    null;
  const hasActiveFilters = Boolean(search.trim()) || statusFilter !== "active,inactive";
  const referenceDescription = references
    .map((reference) => `${REFERENCE_LABELS[reference.type] ?? reference.type} (${reference.count})`)
    .join(", ");

  function renderActions(shift: Shift) {
    if (!canWrite) return null;
    return (
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="outline" onClick={() => openEdit(shift)}>
          <Pencil aria-hidden="true" /> Ubah
        </Button>
        <Button size="sm" variant="outline" onClick={() => openDuplicate(shift)}>
          <Copy aria-hidden="true" /> Duplikat
        </Button>
        {shift.status !== "archived" ? (
          <Button
            size="sm"
            variant="outline"
            onClick={() => setArchiveTarget(shift)}
          >
            <Archive aria-hidden="true" /> Arsipkan
          </Button>
        ) : null}
      </div>
    );
  }

  function renderList() {
    if (!canRead) {
      return (
        <EmptyState
          title="Akses tidak tersedia"
          description="Anda tidak memiliki izin untuk melihat template shift."
        />
      );
    }
    if (!effectiveOrgId) {
      return (
        <EmptyState
          title="Pilih organisasi terlebih dahulu"
          description="Pilih organisasi untuk melihat template shift."
        />
      );
    }
    if (shiftsQuery.isPending) {
      return <LoadingBlock label="Memuat template shift..." />;
    }
    if (shiftsQuery.isError) {
      return (
        <EmptyState
          kind="error"
          title="Template shift gagal dimuat"
          description={mapShiftError(shiftsQuery.error)}
          action={
            <Button size="sm" variant="outline" onClick={() => void shiftsQuery.refetch()}>
              Coba lagi
            </Button>
          }
        />
      );
    }
    if (!shifts.length) {
      return (
        <EmptyState
          title={hasActiveFilters ? "Template shift tidak ditemukan" : "Belum ada template shift"}
          description={
            hasActiveFilters
              ? "Ubah pencarian atau filter status untuk melihat template lain."
              : "Buat template shift terlebih dahulu sebelum menyusun jadwal."
          }
          action={
            hasActiveFilters ? (
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setSearch("");
                  setStatusFilter("active,inactive");
                  setPage(1);
                }}
              >
                Hapus filter
              </Button>
            ) : canWrite ? (
              <Button size="sm" onClick={openCreate}>
                Buat Template
              </Button>
            ) : undefined
          }
        />
      );
    }

    const data = shiftsQuery.data;
    return (
      <>
        <section aria-label="Daftar template shift seluler" className="grid gap-3 md:hidden">
          {shifts.map((shift) => {
            const status = shift.status as ShiftStatus;
            const note = timeNote(shift);
            return (
              <Card key={shift.id} className="border-slate-200 shadow-sm">
                <CardContent className="flex flex-col gap-3 p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      {!siteId && <p className="text-sm">{siteName(shift.office_id)}</p>}
                      <p className="font-mono text-xs text-slate-500">{shift.code}</p>
                      <h2 className="truncate font-semibold text-slate-900">{shift.name}</h2>
                    </div>
                    <Badge variant={STATUS_BADGE[status] ?? "secondary"}>
                      {STATUS_LABELS[status] ?? shift.status}
                    </Badge>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-medium tabular-nums text-slate-900">
                      {formatTime(shift.start_time)} – {formatTime(shift.end_time)}
                    </p>
                    {note ? <Badge variant="info">{note}</Badge> : null}
                  </div>
                  <dl className="grid grid-cols-2 gap-2 border-t border-slate-200/70 pt-3 text-sm">
                    <div>
                      <dt className="text-xs text-slate-500">Durasi kerja</dt>
                      <dd className="font-medium tabular-nums">{durationLabel(shift)}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-slate-500">Istirahat</dt>
                      <dd className="font-medium tabular-nums">{shift.break_duration_minutes} menit</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-slate-500">Toleransi</dt>
                      <dd className="font-medium tabular-nums">{toleranceLabel(shift)}</dd>
                    </div>
                  </dl>
                  {renderActions(shift)}
                </CardContent>
              </Card>
            );
          })}
        </section>

        <div className="hidden md:block">
          <Card className="overflow-hidden border-slate-200 p-0 shadow-sm">
            <Table>
              <TableHeader>
                <TableRow>
                  {!siteId && <TableHead>Lokasi</TableHead>}
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 uppercase tracking-wide"
                      aria-label="Urutkan berdasarkan Kode"
                      onClick={() => toggleSort("code")}
                    >
                      Kode
                      {sortBy === "code" ? (
                        sortDir === "asc" ? <ArrowUp aria-hidden="true" className="size-3.5" /> : <ArrowDown aria-hidden="true" className="size-3.5" />
                      ) : (
                        <ArrowUpDown aria-hidden="true" className="size-3.5" />
                      )}
                    </button>
                  </TableHead>
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 uppercase tracking-wide"
                      aria-label="Urutkan berdasarkan Nama"
                      onClick={() => toggleSort("name")}
                    >
                      Nama
                      {sortBy === "name" ? (
                        sortDir === "asc" ? <ArrowUp aria-hidden="true" className="size-3.5" /> : <ArrowDown aria-hidden="true" className="size-3.5" />
                      ) : (
                        <ArrowUpDown aria-hidden="true" className="size-3.5" />
                      )}
                    </button>
                  </TableHead>
                  <TableHead>
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 uppercase tracking-wide"
                      aria-label="Urutkan berdasarkan Jam"
                      onClick={() => toggleSort("start_time")}
                    >
                      Jam
                      {sortBy === "start_time" ? (
                        sortDir === "asc" ? <ArrowUp aria-hidden="true" className="size-3.5" /> : <ArrowDown aria-hidden="true" className="size-3.5" />
                      ) : (
                        <ArrowUpDown aria-hidden="true" className="size-3.5" />
                      )}
                    </button>
                  </TableHead>
                  <TableHead>Durasi kerja</TableHead>
                  <TableHead>Istirahat</TableHead>
                  <TableHead>Toleransi</TableHead>
                  <TableHead>Status</TableHead>
                  {canWrite ? <TableHead>Aksi</TableHead> : null}
                </TableRow>
              </TableHeader>
              <TableBody>
                {shifts.map((shift) => {
                  const status = shift.status as ShiftStatus;
                  const note = timeNote(shift);
                  return (
                    <TableRow key={shift.id}>
                      {!siteId && <TableCell>{siteName(shift.office_id)}</TableCell>}
                      <TableCell className="font-mono text-xs font-semibold text-slate-900">
                        {shift.code}
                      </TableCell>
                      <TableCell className="font-medium text-slate-900">{shift.name}</TableCell>
                      <TableCell className="whitespace-nowrap tabular-nums">
                        <span>{formatTime(shift.start_time)} – {formatTime(shift.end_time)}</span>
                        {note ? (
                          <span className="block text-xs text-slate-500">{note}</span>
                        ) : null}
                      </TableCell>
                      <TableCell className="whitespace-nowrap tabular-nums">
                        {durationLabel(shift)}
                      </TableCell>
                      <TableCell className="whitespace-nowrap tabular-nums">
                        {shift.break_duration_minutes} menit
                      </TableCell>
                      <TableCell className="whitespace-nowrap tabular-nums">
                        {toleranceLabel(shift)}
                      </TableCell>
                      <TableCell>
                        <Badge variant={STATUS_BADGE[status] ?? "secondary"}>
                          {STATUS_LABELS[status] ?? shift.status}
                        </Badge>
                      </TableCell>
                      {canWrite ? <TableCell>{renderActions(shift)}</TableCell> : null}
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
            <div className="flex flex-col items-center justify-between gap-3 border-t px-4 py-3 sm:flex-row">
              <p className="text-xs text-muted-foreground">
                Halaman {data?.page ?? page} dari {Math.max(1, data?.pages ?? 1)} · {formatNumber(data?.total ?? 0)} template
              </p>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page <= 1}
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                >
                  Sebelumnya
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={!data || page >= data.pages}
                  onClick={() => setPage((current) => current + 1)}
                >
                  Berikutnya
                </Button>
              </div>
            </div>
          </Card>
        </div>
      </>
    );
  }

  const dialogFormFields = (
    <ShiftFormFields
      form={form}
      setForm={setForm}
      errors={errors}
      locked={false}
      disabled={false}
      archived={false}
      isCreate
    />
  );

  const editFormFields = (
    <ShiftFormFields
      form={form}
      setForm={setForm}
      errors={errors}
      locked={referenceLocked}
      disabled={fieldsDisabled}
      archived={editing?.status === "archived"}
    />
  );

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Template shift"
        description="Kelola template shift per lokasi yang dipakai ulang untuk jadwal, matrix shift, roster, patroli, dan cleaning."
        actions={
          canWrite ? (
            <Button onClick={openCreate} disabled={!effectiveOrgId}>
              <Plus aria-hidden="true" /> Buat Template
            </Button>
          ) : null
        }
      />

      {!canRead ? (
        renderList()
      ) : (
        <>
          {hasMultipleOrgs ? (
            <Card className="border-slate-200 shadow-sm">
              <CardContent className="p-4">
                <label className="flex flex-col gap-1 text-sm font-medium">
                  Organisasi
                  <Select
                    aria-label="Pilih organisasi"
                    value={effectiveOrgId}
                    onChange={(event) => changeOrganization(event.target.value)}
                  >
                    {!effectiveOrgId ? <option value="">Pilih organisasi</option> : null}
                    {orgItems
                      .filter((org) => authorizedOrgIds.includes(org.id))
                      .map((org) => (
                        <option key={org.id} value={org.id}>
                          {org.name}
                        </option>
                      ))}
                    {effectiveOrgId && !orgItems.some((org) => org.id === effectiveOrgId) ? (
                      <option value={effectiveOrgId}>{effectiveOrgId}</option>
                    ) : null}
                  </Select>
                </label>
              </CardContent>
            </Card>
          ) : (
            <p className="text-sm text-slate-600">
              Organisasi:{" "}
              <span className="font-medium text-slate-900">
                {selectedOrgName ?? (organizationsQuery.isPending ? "Memuat..." : "—")}
              </span>
            </p>
          )}

          <div className="flex flex-wrap items-end gap-3">
            {sites.length > 1 && <label className="grid gap-1 text-sm font-medium">Cari lokasi
              <Input type="search" value={siteSearch} placeholder="Nama atau kode lokasi"
                onChange={e => setSiteSearch(e.target.value)} />
            </label>}
            <label className="grid gap-1 text-sm font-medium">Lokasi operasional
              <Select value={siteId} disabled={sites.length < 2} onChange={e => {
                setSelectedSite(e.target.value);
                setPage(1);
              }}>
                {sites.length !== 1 && <option value="">Semua Lokasi</option>}
                {sites.filter(s => s.id === siteId || `${s.name} ${s.code}`.toLowerCase().includes(siteSearch.trim().toLowerCase()))
                  .map(s => <option key={s.id} value={s.id}>{s.name} · {s.code}</option>)}
              </Select>
            </label>
            {sitesQuery.isError && <p role="alert">Lokasi gagal dimuat.</p>}
            {canWrite && available.length > 1 && (
              <CopySites key={effectiveOrgId + siteId} sites={available} destination={siteId}
                org={effectiveOrgId} refresh={invalidate} />
            )}
          </div>
          {canWrite && effectiveOrgId && <ReviewTemplates key={effectiveOrgId} org={effectiveOrgId}
            sites={available} refresh={invalidate} />}
          <section
            aria-label="Pencarian dan filter template shift"
            className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:flex-row lg:items-end lg:justify-between"
          >
            <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-end">
              <label htmlFor="shift-search" className="flex min-w-0 flex-1 flex-col gap-1 text-sm font-medium">
                Cari template
                <div className="relative">
                  <Search
                    aria-hidden="true"
                    className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500"
                  />
                  <Input
                    id="shift-search"
                    type="search"
                    value={search}
                    onChange={(event) => {
                      setSearch(event.target.value);
                      setPage(1);
                    }}
                    placeholder="Cari kode atau nama template..."
                    className="pl-9"
                  />
                </div>
              </label>
              <label htmlFor="shift-status-filter" className="flex flex-col gap-1 text-sm font-medium">
                Status
                <Select
                  id="shift-status-filter"
                  aria-label="Filter status"
                  value={statusFilter}
                  onChange={(event) => {
                    setStatusFilter(event.target.value as StatusFilter);
                    setPage(1);
                  }}
                >
                  <option value="active,inactive">Aktif &amp; Nonaktif</option>
                  <option value="active">Aktif</option>
                  <option value="inactive">Nonaktif</option>
                  <option value="archived">Arsip</option>
                  <option value="all">Semua</option>
                </Select>
              </label>
              <label htmlFor="shift-page-size" className="flex flex-col gap-1 text-sm font-medium">
                Baris per halaman
                <Select
                  id="shift-page-size"
                  value={String(pageSize)}
                  onChange={(event) => {
                    setPageSize(Number(event.target.value));
                    setPage(1);
                  }}
                >
                  {PAGE_SIZES.map((size) => (
                    <option key={size} value={size}>
                      {size}
                    </option>
                  ))}
                </Select>
              </label>
            </div>
            <p className="text-xs text-muted-foreground">
              Total {formatNumber(shiftsQuery.data?.total ?? 0)} template sesuai filter
            </p>
          </section>

          {renderList()}
        </>
      )}

      <Dialog
        open={dialogMode !== null}
        onOpenChange={(open) => {
          if (!open) requestClose();
        }}
      >
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>
              {dialogMode === "duplicate" ? "Duplikat Template Shift" : "Buat Template Shift"}
            </DialogTitle>
            <DialogDescription>
              Template disimpan ke organisasi {selectedOrgName ?? "terpilih"} dan langsung tersedia untuk penjadwalan.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmit} className="flex flex-col gap-4" noValidate>
            <label className="grid gap-1 text-sm font-medium">Lokasi pemilik
              <Select value={owner} disabled={dialogMode === "duplicate"} onChange={e => setOwner(e.target.value)}>
                <option value="">Pilih lokasi operasional</option>
                {available.map(s => <option key={s.id} value={s.id}>{s.name} · {s.code}</option>)}
              </Select>
            </label>
            {dialogFormFields}
            {formError ? (
              <p role="alert" className="text-sm text-destructive">
                {formError}
              </p>
            ) : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={requestClose}>
                Batal
              </Button>
              <Button type="submit" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Menyimpan..." : "Simpan Template"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Sheet
        open={Boolean(editing)}
        onOpenChange={(open) => {
          if (!open) requestClose();
        }}
      >
        <SheetContent>
          <SheetHeader>
            <SheetTitle>Ubah Template Shift</SheetTitle>
            <SheetDescription>
              Perubahan berlalu untuk penjadwalan berikutnya. Template yang sudah dipakai data operasional hanya dapat diubah nama dan statusnya.
            </SheetDescription>
          </SheetHeader>

          {detailLoading ? (
            <LoadingBlock label="Memuat rincian referensi..." />
          ) : detailError ? (
            <Alert variant="destructive">
              <div className="flex flex-col gap-2">
                <span>Rincian referensi template gagal dimuat.</span>
                <div>
                  <Button size="sm" variant="outline" onClick={() => void detailQuery.refetch()}>
                    Coba lagi
                  </Button>
                </div>
              </div>
            </Alert>
          ) : referenceLocked ? (
            <Alert variant="warning">
              <div className="flex flex-col gap-1">
                <p className="font-medium">Template sudah dipakai data operasional</p>
                <p>
                  Referensi: {referenceDescription}. Kode, jam, istirahat, dan toleransi dikunci. Hanya nama dan status yang dapat diubah.
                </p>
              </div>
            </Alert>
          ) : null}

          <form onSubmit={handleSubmit} className="flex flex-1 flex-col gap-4" noValidate>
            {editFormFields}
            {formError ? (
              <p role="alert" className="text-sm text-destructive">
                {formError}
              </p>
            ) : null}
            <SheetFooter>
              <Button type="button" variant="outline" onClick={requestClose}>
                Batal
              </Button>
              <Button
                type="submit"
                disabled={saveMutation.isPending || fieldsDisabled}
              >
                {saveMutation.isPending ? "Menyimpan..." : "Simpan Template"}
              </Button>
            </SheetFooter>
          </form>
        </SheetContent>
      </Sheet>

      <ConfirmDialog
        open={discardOpen}
        onOpenChange={(open) => {
          setDiscardOpen(open);
          if (!open) setPendingHref(null);
        }}
        title="Buang perubahan?"
        description="Perubahan yang belum disimpan akan hilang."
        confirmLabel="Buang perubahan"
        destructive
        onConfirm={confirmDiscard}
      />

      <ConfirmDialog
        open={Boolean(archiveTarget)}
        onOpenChange={(open) => {
          if (!open) setArchiveTarget(null);
        }}
        title="Arsipkan template shift?"
        description="Riwayat dan data operasional yang menggunakan template ini tetap tersimpan. Template yang diarsipkan tidak dapat diaktifkan kembali."
        confirmLabel="Arsipkan"
        destructive
        pending={archiveMutation.isPending}
        onConfirm={() => {
          if (archiveTarget) archiveMutation.mutate(archiveTarget);
        }}
      />
    </div>
  );
}

type Site = { id: string; name: string; code: string; status: string };
type CopyResult = { office_id: string; source_id: string; code: string; reason: string | null };

function CopySites({ sites, org, destination, refresh }: {
  sites: Site[]; org: string; destination: string; refresh: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState("");
  const [templates, setTemplates] = useState<string[]>([]);
  const [targets, setTargets] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const rows = useQuery({
    queryKey: ["shifts", "copy", org, source, page],
    enabled: open && Boolean(source),
    queryFn: () => api.get<Paginated<Shift>>(endpoints.shifts.list, {
      params: { organization_id: org, office_id: source, status: "active", page_size: 100, page },
    }),
  });
  const copy = useMutation({
    mutationFn: (preview: boolean) => api.post<CopyResult[]>(endpoints.shifts.copy, {
      source_office_id: source, shift_ids: templates, office_ids: targets, preview,
    }),
    onSuccess: (_, preview) => { if (!preview) refresh(); },
  });
  const done = copy.isSuccess && !copy.variables;
  const skipped = copy.data?.filter(row => row.reason).length ?? 0;
  function toggle(ids: string[], id: string) {
    return ids.includes(id) ? ids.filter(item => item !== id) : [...ids, id];
  }
  return (
    <Dialog open={open} onOpenChange={next => { if (!copy.isPending) setOpen(next); }}>
      <Button variant="outline" onClick={() => {
        setSource(""); setPage(1); setTemplates([]); setTargets(destination ? [destination] : []);
        copy.reset(); setOpen(true);
      }}><Copy aria-hidden="true" /> Salin dari Lokasi Lain</Button>
      <DialogContent className="max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Salin template shift</DialogTitle>
          <DialogDescription>Jam mengikuti waktu lokal tujuan. Kode yang sudah ada akan dilewati.</DialogDescription>
        </DialogHeader>
        {!copy.data ? (
          <fieldset className="grid gap-3 text-sm" disabled={copy.isPending}>
            <label>Lokasi sumber
              <Select value={source} onChange={e => {
                setSource(e.target.value); setTemplates([]); setPage(1);
                setTargets(targets.filter(id => id !== e.target.value));
              }}>
                <option value="">Pilih lokasi</option>
                {sites.map(site => <option key={site.id} value={site.id}>{site.name} · {site.code}</option>)}
              </Select>
            </label>
            {source && <>
              <strong>Template aktif ({templates.length}/100)</strong>
              {rows.isPending && <p>Memuat template…</p>}
              {rows.isError && <p role="alert">Gagal memuat template.</p>}
              {rows.data?.total === 0 && <p>Lokasi ini belum memiliki template shift aktif.</p>}
              {rows.data?.items.map(row => <label key={row.id}>
                <input type="checkbox" checked={templates.includes(row.id)}
                  disabled={templates.length >= 100 && !templates.includes(row.id)}
                  onChange={() => setTemplates(toggle(templates, row.id))} /> {row.code} · {row.name} · {formatTime(row.start_time)}–{formatTime(row.end_time)}
              </label>)}
              {(rows.data?.pages ?? 0) > 1 && <div>
                <Button disabled={page === 1} onClick={() => setPage(page - 1)}>Sebelumnya</Button>
                <Button disabled={page === rows.data?.pages} onClick={() => setPage(page + 1)}>Berikutnya</Button>
              </div>}
              <strong>Lokasi tujuan ({targets.length}/100)</strong>
              {sites.filter(site => site.id !== source).map(site => <label key={site.id}>
                <input type="checkbox" checked={targets.includes(site.id)}
                  disabled={targets.length >= 100 && !targets.includes(site.id)}
                  onChange={() => setTargets(toggle(targets, site.id))} /> {site.name} · {site.code}
              </label>)}
            </>}
          </fieldset>
        ) : (
          <div className="grid gap-2 text-sm">
            <strong>{copy.data.length - skipped} {done ? "berhasil dibuat" : "akan dibuat"}, {skipped} dilewati</strong>
            {copy.data.map(row => <p key={row.source_id + row.office_id}>
              {sites.find(s => s.id === row.office_id)?.name} · {row.code} · {row.reason ?? (done ? "Berhasil" : "Siap disalin")}
            </p>)}
          </div>
        )}
        {copy.isError && <p role="alert">{mapShiftError(copy.error)}</p>}
        <DialogFooter>
          <Button variant="outline" disabled={copy.isPending} onClick={() => setOpen(false)}>{done ? "Selesai" : "Batal"}</Button>
          {!done && <Button disabled={copy.isPending || !templates.length || !targets.length || copy.data?.length === skipped}
            onClick={() => copy.mutate(!copy.data)}>{copy.data ? "Konfirmasi Salin" : "Tinjau Salinan"}</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ReviewTemplates({ org, sites, refresh }: { org: string; sites: Site[]; refresh: () => void }) {
  const [site, setSite] = useState("");
  const pending = useQuery({
    queryKey: ["shift-review", org],
    queryFn: () => api.get<Shift[]>("admin/shifts/review", { params: { organization_id: org } }),
    retry: false,
  });
  const assign = useMutation({
    mutationFn: (id: string) => api.post(`admin/shifts/review/${id}`, {}, {
      params: { organization_id: org, office_id: site },
    }),
    onSuccess: async () => { refresh(); await pending.refetch(); },
  });
  if (pending.isError && !(pending.error instanceof ApiError && pending.error.status === 403)) {
    return <p role="alert">Daftar peninjauan migrasi gagal dimuat.</p>;
  }
  if (!pending.data?.length) return null;
  return (
    <details className="rounded-xl border p-4 text-sm">
      <summary className="cursor-pointer font-medium">Tinjau template lama yang belum digunakan ({pending.data.length})</summary>
      <p className="my-3">Pilih lokasi pemilik. Konfigurasi dan status lama tetap berlaku. Lokasi tidak dapat diubah setelah disimpan.</p>
      <Select aria-label="Lokasi pemilik template lama" value={site} onChange={e => setSite(e.target.value)}>
        <option value="">Pilih lokasi</option>
        {sites.map(s => <option key={s.id} value={s.id}>{s.name} · {s.code}</option>)}
      </Select>
      {pending.data.map(row => <div className="flex flex-wrap items-center justify-between gap-2 border-b py-2" key={row.id}>
        <span>{row.code} · {row.name} · {formatTime(row.start_time)}–{formatTime(row.end_time)} · {row.status}</span>
        <Button size="sm" disabled={!site || assign.isPending}
          onClick={() => assign.mutate(row.id)}>Tetapkan lokasi</Button>
      </div>)}
      {assign.isError && <p role="alert">{mapShiftError(assign.error)}</p>}
    </details>
  );
}
