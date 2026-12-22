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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useToast } from "@/components/ui/toast";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { Department, Organization, Paginated, Position } from "@/lib/api/types";

type Kind = "departments" | "positions";
type Item = Department | Position;

type FormValues = { code: string; name: string; description: string };
const EMPTY_FORM: FormValues = { code: "", name: "", description: "" };

export default function StructurePage() {
  const { session, can } = useSession();
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<Kind>("departments");
  const [organizationId, setOrganizationId] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [form, setForm] = useState<FormValues>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);

  const isSuperAdmin = Boolean(session?.permissions.is_super_admin);
  const defaultOrgId = session?.permissions.organization_id ?? "";
  const effectiveOrgId = isSuperAdmin ? organizationId : defaultOrgId;
  const canWrite = can(kind === "departments" ? "departments.write" : "positions.write");

  const organizationsQuery = useQuery({
    queryKey: ["organizations", "structure-options"],
    queryFn: () => api.get<Paginated<Organization>>(endpoints.organizations.list, {
      params: { page: 1, page_size: 100 },
    }),
    enabled: isSuperAdmin,
  });

  const itemsQuery = useQuery({
    queryKey: ["structure", kind, effectiveOrgId],
    queryFn: () => api.get<Paginated<Item>>(endpoints[kind].list, {
      params: { page: 1, page_size: 100, organization_id: effectiveOrgId || undefined },
    }),
    enabled: Boolean(effectiveOrgId) && can("departments.read"),
  });

  const createMutation = useMutation({
    mutationFn: () => api.post<Item>(endpoints[kind].create, {
      code: form.code.trim().toUpperCase(),
      name: form.name.trim(),
      description: form.description.trim() || undefined,
    }, { params: { organization_id: effectiveOrgId } }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["structure"] });
      setDialogOpen(false);
      setForm(EMPTY_FORM);
      setFormError(null);
      toast({ title: kind === "departments" ? "Divisi tersimpan" : "Jabatan tersimpan", variant: "success" });
    },
    onError: (error) => setFormError((error as Error).message),
  });

  function openCreate() {
    setForm(EMPTY_FORM);
    setFormError(null);
    setDialogOpen(true);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!effectiveOrgId || !form.code.trim() || !form.name.trim()) {
      setFormError("Organisasi, kode, dan nama wajib diisi.");
      return;
    }
    createMutation.mutate();
  }

  function renderList() {
    if (itemsQuery.isPending) return <LoadingBlock label="Memuat data..." />;
    if (itemsQuery.isError) return <EmptyState kind="error" title="Data gagal dimuat" />;
    const items = itemsQuery.data?.items ?? [];
    if (!items.length) {
      return (
        <EmptyState
          title={kind === "departments" ? "Belum ada divisi" : "Belum ada jabatan"}
          description="Buat data master terlebih dahulu sebelum memilihnya di profil karyawan."
          action={canWrite ? <Button size="sm" onClick={openCreate}>Buat</Button> : undefined}
        />
      );
    }
    return (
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
                  {item.status === "active" ? "Aktif" : item.status}
                </Badge>
              </div>
              {item.description ? <p className="text-sm text-slate-600">{item.description}</p> : null}
            </CardContent>
          </Card>
        ))}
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
            {kind === "departments" ? "Buat Divisi" : "Buat Jabatan"}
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
                onChange={(event) => setOrganizationId(event.target.value)}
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

      <Tabs value={kind} onValueChange={(value) => setKind(value as Kind)}>
        <TabsList>
          <TabsTrigger value="departments">Divisi</TabsTrigger>
          <TabsTrigger value="positions">Jabatan</TabsTrigger>
        </TabsList>
        <TabsContent value="departments">{renderList()}</TabsContent>
        <TabsContent value="positions">{renderList()}</TabsContent>
      </Tabs>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{kind === "departments" ? "Buat Divisi" : "Buat Jabatan"}</DialogTitle>
            <DialogDescription>
              Data master disimpan ke organisasi yang dipilih dan langsung tersedia di form karyawan.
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
              <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>Batal</Button>
              <Button type="submit" disabled={createMutation.isPending}>
                {createMutation.isPending ? "Menyimpan..." : "Simpan"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
