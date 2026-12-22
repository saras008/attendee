"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlugZap, Save } from "lucide-react";
import { useState, type FormEvent } from "react";

import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Alert, LoadingBlock } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { StorageConnectionResult, StorageProfileView, StorageSettingsData } from "@/lib/api/types";

const backendLabels: Record<StorageProfileView["backend"], string> = {
  local: "Penyimpanan lokal server",
  s3: "S3-compatible (Cloudflare R2, AWS S3, MinIO, dll.)",
};

const settingsKey = ["admin-storage-settings"];

type StorageForm = {
  backend: StorageProfileView["backend"];
  label: string;
  bucket: string;
  region: string;
  endpoint_url: string;
  access_key_id: string;
  secret_access_key: string;
};

function toForm(profile: StorageProfileView): StorageForm {
  return {
    backend: profile.backend,
    label: profile.label ?? "",
    bucket: profile.bucket ?? "",
    region: profile.region ?? "",
    endpoint_url: profile.endpoint_url ?? "",
    access_key_id: "",
    secret_access_key: "",
  };
}

export default function StorageSettingsPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: settingsKey,
    queryFn: () => api.get<StorageSettingsData>(endpoints.admin.storageSettings),
    staleTime: 10_000,
  });

  const saveMutation = useMutation({
    mutationFn: (form: StorageForm) =>
      api.put<StorageSettingsData>(endpoints.admin.storageSettings, {
        backend: form.backend,
        label: form.label || null,
        bucket: form.bucket || null,
        region: form.region || null,
        endpoint_url: form.endpoint_url || null,
        access_key_id: form.access_key_id || null,
        secret_access_key: form.secret_access_key || null,
      }),
    onSuccess: (data) => {
      queryClient.setQueryData(settingsKey, data);
      toast({
        title: "Penyimpanan bukti diperbarui",
        description: "Unggahan baru memakai penyimpanan ini. Bukti lama tetap dibaca dari lokasi asalnya.",
        variant: "success",
      });
    },
    onError: (e) => toast({ title: "Gagal menyimpan", description: (e as Error).message, variant: "error" }),
  });

  const testMutation = useMutation({
    mutationFn: () => api.post<StorageConnectionResult>(endpoints.admin.storageSettingsTest),
    onSuccess: (result) =>
      toast({
        title: result.ok ? "Koneksi berhasil" : "Koneksi gagal",
        description: result.message,
        variant: result.ok ? "success" : "error",
      }),
    onError: (e) => toast({ title: "Tes koneksi gagal", description: (e as Error).message, variant: "error" }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Penyimpanan bukti absensi"
        description="Tentukan tempat penyimpanan foto selfie absensi untuk seluruh organisasi. Bukti lama tetap dibaca dari penyimpanan tempat ia diunggah."
      />

      {query.isError ? (
        <Alert variant="destructive">
          <p>Pengaturan penyimpanan tidak dapat dimuat.</p>
        </Alert>
      ) : null}

      {query.isPending ? (
        <LoadingBlock label="Memuat pengaturan…" />
      ) : query.data ? (
        <>
          {!query.data.secret_key_configured ? (
            <Alert variant="destructive">
              <p>STORAGE_SECRET_KEY belum diatur di server. Kredensial S3 tidak dapat disimpan sampai kunci enkripsi diatur.</p>
            </Alert>
          ) : null}

          <Card>
            <CardContent className="space-y-2 p-4">
              <p className="text-sm font-medium">Pengaturan aktif</p>
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <Badge variant="success">{backendLabels[query.data.active.backend]}</Badge>
                <span className="text-muted-foreground">
                  Sumber: {query.data.source === "database" ? "database (superadmin)" : "environment (.env)"}
                </span>
              </div>
              {query.data.active.bucket ? (
                <p className="text-sm text-muted-foreground">
                  Bucket: {query.data.active.bucket}
                  {query.data.active.endpoint_url ? ` · ${query.data.active.endpoint_url}` : ""}
                </p>
              ) : null}
            </CardContent>
          </Card>

          <StorageSettingsForm
            key={query.data.active.id ?? "environment"}
            initial={query.data.active}
            secretKeyConfigured={query.data.secret_key_configured}
            saving={saveMutation.isPending}
            testing={testMutation.isPending}
            onSave={(form) => saveMutation.mutate(form)}
            onTest={() => testMutation.mutate()}
          />

          {query.data.history.length ? (
            <Card>
              <CardContent className="space-y-2 p-4">
                <p className="text-sm font-medium">Riwayat pengaturan</p>
                <ul className="divide-y text-sm">
                  {query.data.history.map((item) => (
                    <li key={item.id ?? item.created_at ?? item.backend} className="flex flex-wrap items-center justify-between gap-2 py-2">
                      <span>
                        {backendLabels[item.backend]}
                        {item.bucket ? ` · ${item.bucket}` : ""}
                      </span>
                      <span className="text-muted-foreground">
                        {item.is_active ? "Aktif" : "Nonaktif"}
                        {item.created_at ? ` · ${new Date(item.created_at).toLocaleString("id-ID")}` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}
        </>
      ) : null}
    </div>
  );
}

function StorageSettingsForm({
  initial,
  secretKeyConfigured,
  saving,
  testing,
  onSave,
  onTest,
}: {
  initial: StorageProfileView;
  secretKeyConfigured: boolean;
  saving: boolean;
  testing: boolean;
  onSave: (form: StorageForm) => void;
  onTest: () => void;
}) {
  const [form, setForm] = useState<StorageForm>(() => toForm(initial));
  const isS3 = form.backend === "s3";

  function update<K extends keyof StorageForm>(key: K, value: StorageForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSave(form);
  }

  const credentialPlaceholder = initial.has_credentials ? "Kosongkan untuk memakai kredensial tersimpan" : "";

  return (
    <form onSubmit={handleSubmit} className="space-y-4 rounded-lg border bg-card p-4">
      <div className="grid gap-4 md:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span className="font-medium">Jenis penyimpanan</span>
          <Select value={form.backend} onChange={(e) => update("backend", e.target.value as StorageForm["backend"])}>
            <option value="local">Penyimpanan lokal server</option>
            <option value="s3">S3-compatible (R2 / S3 / MinIO)</option>
          </Select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="font-medium">Label</span>
          <Input value={form.label} onChange={(e) => update("label", e.target.value)} placeholder="Contoh: R2 produksi" />
        </label>
        {isS3 ? (
          <>
            <label className="space-y-1 text-sm">
              <span className="font-medium">Bucket</span>
              <Input value={form.bucket} onChange={(e) => update("bucket", e.target.value)} required />
            </label>
            <label className="space-y-1 text-sm">
              <span className="font-medium">Region</span>
              <Input value={form.region} onChange={(e) => update("region", e.target.value)} placeholder="auto (R2) atau us-east-1" />
            </label>
            <label className="space-y-1 text-sm md:col-span-2">
              <span className="font-medium">Endpoint URL</span>
              <Input
                value={form.endpoint_url}
                onChange={(e) => update("endpoint_url", e.target.value)}
                placeholder="https://<account>.r2.cloudflarestorage.com"
              />
            </label>
            <label className="space-y-1 text-sm">
              <span className="font-medium">Access key ID</span>
              <Input
                value={form.access_key_id}
                onChange={(e) => update("access_key_id", e.target.value)}
                autoComplete="off"
                placeholder={credentialPlaceholder}
              />
            </label>
            <label className="space-y-1 text-sm">
              <span className="font-medium">Secret access key</span>
              <Input
                type="password"
                value={form.secret_access_key}
                onChange={(e) => update("secret_access_key", e.target.value)}
                autoComplete="new-password"
                placeholder={credentialPlaceholder}
              />
            </label>
          </>
        ) : null}
      </div>
      <p className="text-xs text-muted-foreground">
        Kredensial dienkripsi di database dan tidak pernah ditampilkan kembali. Tes koneksi menguji pengaturan yang sudah tersimpan.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={saving || (isS3 && !secretKeyConfigured)}>
          <Save />
          Simpan
        </Button>
        <Button type="button" variant="outline" onClick={onTest} disabled={testing}>
          <PlugZap />
          Tes koneksi
        </Button>
      </div>
    </form>
  );
}
