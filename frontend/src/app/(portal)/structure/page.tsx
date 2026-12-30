"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useState } from "react";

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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Department, Organization, Paginated, Position } from "@/lib/api/types";

type Kind = "departments" | "positions";
type Item = Department | Position;
type StatusFilter = "" | "active" | "inactive";
type FormValues = { code: string; name: string; description: string };
type DialogState = { mode: "create" } | { mode: "edit"; item: Item } | null;

const EMPTY_FORM: FormValues = { code: "", name: "", description: "" };
const PAGE_SIZE = 20;
const CODE_PATTERN = /^[A-Z0-9_-]+$/;

const LABELS: Record<Kind, string> = { departments: "Divisi", positions: "Jabatan" };

export default function StructurePage() {
  return (
    <Suspense fallback={<LoadingBlock label="Memuat data..." />}>
      <StructureRouter />
    </Suspense>
  );
}

function StructureRouter() {
  const searchParams = useSearchParams();
  const kind: Kind = searchParams.get("tab") === "positions" ? "positions" : "departments";
  const [organizationId, setOrganizationId] = useState("");
  return (
    <StructureContent
      key={kind}
      kind={kind}
      organizationId={organizationId}
      onOrganizationChange={setOrganizationId}
    />
  );
}

function StructureContent({
  kind,
  organizationId,
  onOrganizationChange,
}: {
  kind: Kind;
  organizationId: string;
  onOrganizationChange: (value: string) => void;
}) {
  const router = useRouter();
  const { session, can } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const debouncedSearch = useDebouncedValue(search);
  const [status, setStatus] = useState<StatusFilter>("");
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<DialogState>(null);
  const [form, setForm] = useState<FormValues>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const isSuperAdmin = Boolean(session?.permissions.is_super_admin);
  const defaultOrgId = session?.permissions.organization_id ?? "";
  const effectiveOrgId = isSuperAdmin ? organizationId : defaultOrgId;
  const canRead = can(kind === "departments" ? "departments.read" : "positions.read");
  const canWrite = can(kind === "departments" ? "departments.write" : "positions.write");
  const label = LABELS[kind];

  const organizationsQuery = useQuery({
    queryKey: ["organizations", "structure-options"],
    queryFn: () => api.get<Paginated<Organization>>(endpoints.organizations.list, {
      params: { page: 1, page_size: 100 },
    }),
    enabled: isSuperAdmin,
  });

  const itemsQuery = useQuery({
    queryKey: ["structure", kind, effectiveOrgId, debouncedSearch, status, page],
    queryFn: () => api.get<Paginated<Item>>(endpoints[kind].list, {
      params: {
        page,
        page_size: PAGE_SIZE,
        organization_id: effectiveOrgId || undefined,
        search: debouncedSearch.trim() || undefined,
        status: status || undefined,
      },
    }),
    enabled: Boolean(effectiveOrgId) && canRead,
  });

  const saveMutation = useMutation({
    mutationFn: () => {
      const payload = {
        code: form.code.trim().toUpperCase(),
        name: form.name.trim(),
        description: dialog?.mode === "edit"
          ? form.description.trim() || null
          : form.description.trim() || undefined,
      };
      if (dialog?.mode === "edit") {
        return api.patch<Item>(endpoints[kind].detail(dialog.item.id), payload);
      }
      return api.post<Item>(endpoints[kind].create, payload, {
        params: { organization_id: effectiveOrgId },
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["structure"] });
      setDialog(null);
      setForm(EMPTY_FORM);
      setFormError(null);
      toast({ title: `${label} tersimpan`, variant: "success" });
    },
    onError: (error) => setFormError((error as Error).message),
  });

  const statusMutation = useMutation({
    mutationFn: (item: Item) => api.patch<Item>(endpoints[kind].status(item.id), {
      status: item.status === "active" ? "inactive" : "active",
    }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["structure"] });
      toast({ title: "Status diperbarui", variant: "success" });
    },
    onError: (error) => toast({
      title: "Status gagal diperbarui",
      description: (error as Error).message,
      variant: "error",
    }),
  });

  function openCreate() {
    setForm(EMPTY_FORM);
    setFormError(null);
    setDialog({ mode: "create" });
  }

  function openEdit(item: Item) {
    setForm({
      code: item.code,
      name: item.name,
      description: item.description ?? "",
    });
    setFormError(null);
    setDialog({ mode: "edit", item });
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!effectiveOrgId || !form.code.trim() || !form.name.trim()) {
      setFormError("Organisasi, kode, dan nama wajib diisi.");
      return;
    }
    const normalizedCode = form.code.trim().toUpperCase();
    if (!CODE_PATTERN.test(normalizedCode) || normalizedCode.length > 50) {
      setFormError("Kode hanya boleh berisi huruf A-Z, angka, tanda hubung, atau garis bawah (maksimal 50 karakter).");
      return;
    }
    if (form.name.trim().length > 150 || form.description.trim().length > 2000) {
      setFormError("Nama maksimal 150 karakter dan deskripsi maksimal 2000 karakter.");
      return;
    }
    saveMutation.mutate();
  }

  function switchTab(next: string) {
    const target: Kind = next === "positions" ? "positions" : "departments";
    router.replace(`/structure?tab=${target}`, { scroll: false });
  }

  function renderList() {
    if (isSuperAdmin && !effectiveOrgId) {
      return <EmptyState title="Pilih organisasi terlebih dahulu" description="Pilih organisasi di atas untuk melihat atau membuat data master." />;
    }
    if (!canRead) {
      return <EmptyState title="Akses tidak tersedia" description="Anda tidak memiliki izin untuk melihat data master ini." />;
    }
    if (itemsQuery.isPending) return <LoadingBlock label="Memuat data..." />;
    if (itemsQuery.isError) {
      return (
        <EmptyState
          kind="error"
          title="Data gagal dimuat"
          action={
            <Button size="sm" variant="outline" onClick={() => void itemsQuery.refetch()}>
              Coba lagi
            </Button>
          }
        />
      );
    }
    const items = itemsQuery.data?.items ?? [];
    if (!items.length) {
      return (
        <EmptyState
          title={search || status ? `${label} tidak ditemukan` : `Belum ada ${label.toLowerCase()}`}
          description="Buat data master terlebih dahulu sebelum memilihnya di profil karyawan."
          action={canWrite && !search && !status ? <Button size="sm" onClick={openCreate}>Buat</Button> : undefined}
        />
      );
    }
    const data = itemsQuery.data;
    return (
      <div className="flex flex-col gap-4">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {items.map((item) => (
            <Card key={item.id} className="border-slate-200 shadow-sm">
              <CardContent className="flex flex-col gap-2 p-5">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-900">{item.name}</p>
                    <p className="font-mono text-xs text-slate-500">{item.code}</p>
                  </div>
                  <Badge variant={item.status === "active" ? "success" : "secondary"}>
                    {item.status === "active" ? "Aktif" : "Nonaktif"}
                  </Badge>
                </div>
                {item.description ? <p className="text-sm text-slate-600">{item.description}</p> : null}
                {canWrite ? (
                  <div className="mt-1 flex flex-wrap gap-2">
                    <Button variant="outline" size="sm" onClick={() => openEdit(item)}>
                      <Pencil aria-hidden="true" /> Edit
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={statusMutation.isPending}
                      onClick={() => statusMutation.mutate(item)}
                    >
                      {item.status === "active" ? "Nonaktifkan" : "Aktifkan"}
                    </Button>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
        {data && data.total > 0 ? (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Sebelumnya</Button>
            Halaman {data.page} dari {Math.max(1, data.pages)} · {data.total} {label.toLowerCase()}
            <Button variant="outline" size="sm" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Berikutnya</Button>
          </div>
        ) : null}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Divisi & Jabatan"
        description="Data master struktur organisasi. Pilihan ini dipakai saat membuat atau mengedit profil karyawan."
        actions={canWrite ? (
          <Button onClick={openCreate}>
            <Plus aria-hidden="true" />
            Buat {label}
          </Button>
        ) : null}
      />

      {isSuperAdmin ? (
        <Card className="border-slate-200 shadow-sm">
          <CardContent className="p-4">
            <label className="flex flex-col gap-1 text-sm font-medium">
              Organisasi
              <Select
                value={organizationId}
                onChange={(event) => { onOrganizationChange(event.target.value); setPage(1); }}
                aria-label="Pilih organisasi struktur"
              >
                <option value="">Pilih organisasi</option>
                {(organizationsQuery.data?.items ?? []).map((org) => (
                  <option key={org.id} value={org.id}>{org.name}</option>
                ))}
              </Select>
            </label>
          </CardContent>
        </Card>
      ) : null}

      {canRead ? (
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-56 flex-1 flex-col gap-1 text-sm font-medium">
            Cari {label.toLowerCase()}
            <Input
              value={search}
              onChange={(event) => { setSearch(event.target.value); setPage(1); }}
              placeholder="Cari nama atau kode"
              aria-label={`Cari ${label.toLowerCase()}`}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium">
            Status
            <Select
              value={status}
              onChange={(event) => { setStatus(event.target.value as StatusFilter); setPage(1); }}
              aria-label="Filter status"
            >
              <option value="">Semua status</option>
              <option value="active">Aktif</option>
              <option value="inactive">Nonaktif</option>
            </Select>
          </label>
        </div>
      ) : null}

      <Tabs value={kind} onValueChange={switchTab}>
        <TabsList>
          <TabsTrigger value="departments">Divisi</TabsTrigger>
          <TabsTrigger value="positions">Jabatan</TabsTrigger>
        </TabsList>
        <TabsContent value="departments">{renderList()}</TabsContent>
        <TabsContent value="positions">{renderList()}</TabsContent>
      </Tabs>

      <Dialog open={Boolean(dialog)} onOpenChange={(open) => { if (!open) setDialog(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{dialog?.mode === "edit" ? `Edit ${label}` : `Buat ${label}`}</DialogTitle>
            <DialogDescription>
              {dialog?.mode === "edit"
                ? "Perubahan data master langsung berlaku pada pilihan profil karyawan."
                : "Data master disimpan ke organisasi yang dipilih dan langsung tersedia di form karyawan."}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={submit} className="flex flex-col gap-4">
            <label className="flex flex-col gap-1 text-sm font-medium">
              Kode
              <Input value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} placeholder="CLEANING" />
            </label>
            <label className="flex flex-col gap-1 text-sm font-medium">
              Nama
              <Input value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="Cleaning Service" />
            </label>
            <label className="flex flex-col gap-1 text-sm font-medium">
              Deskripsi (opsional)
              <Input value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
            </label>
            {formError ? <p role="alert" className="text-sm text-destructive">{formError}</p> : null}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialog(null)}>Batal</Button>
              <Button type="submit" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Menyimpan..." : "Simpan"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
