"use client";

import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Alert } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api, apiDownload } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";

interface ImportIssue {
  row: number;
  field: string;
  message: string;
}

interface ImportResult {
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  created: number;
  errors: ImportIssue[];
  retry_csv?: string;
  preview: Array<{ outcome: string; changes?: Record<string,string[]>; differences?: string[]; row: number; employee_number: string; full_name: string; service_line: string }>;
}

const fieldLabels: Record<string, string> = {
  department_id: "Divisi", position_id: "Jabatan",
  employee_number: "Nomor karyawan",
  full_name: "Nama lengkap",
  email: "Email",
  phone: "Telepon",
  gender: "Jenis kelamin",
  date_of_birth: "Tanggal lahir",
  hire_date: "Tanggal mulai kerja",
  employment_type: "Jenis kepegawaian",
  employment_status: "Status kepegawaian",
  department_code: "Kode divisi",
  position_code: "Kode jabatan",
  office_codes: "Kode lokasi",
  service_line: "Lini layanan",
  csv: "Format CSV",
};

const fixes: Record<string, string> = {
  required: "Isi kolom wajib ini.",
  "invalid characters": "Gunakan huruf, angka, garis bawah, atau tanda hubung.",
  "duplicate employee number": "Gunakan nomor yang belum dipakai di file atau organisasi.",
  "duplicate email": "Gunakan email yang belum dipakai di file atau organisasi.",
  "invalid email": "Masukkan alamat email yang valid.",
  "invalid ISO date": "Gunakan format YYYY-MM-DD.",
  "invalid gender": "Pilih male, female, atau other.",
  "invalid employment type": "Pilih full_time, part_time, contract, atau intern.",
  "invalid employment status": "Pilih active, onboarding, on_leave, atau terminated.",
  "invalid service line": "Pilih security, cleaning, atau manpower.",
  "unknown department code": "Gunakan kode divisi aktif dari organisasi tujuan.",
  "unknown position code": "Gunakan kode jabatan aktif dari organisasi tujuan.",
  "too many columns": "Periksa tanda kutip dan jumlah kolom terhadap template.",
};

function correction(message: string) {
  if (message.startsWith("unknown office codes:")) return "Gunakan kode lokasi aktif dari organisasi tujuan, dipisahkan dengan |.";
  const limit = /^maximum (\d+) characters$/.exec(message);
  return limit ? `Batasi hingga ${limit[1]} karakter.` : fixes[message] ?? message;
}

function csvCell(value: string | number) {
  const text = String(value);
  const safe = /^[\s]*[=+@-]|^[\t\r\n]/.test(text) ? `'${text}` : text;
  return `"${safe.replaceAll('"', '""')}"`;
}

function downloadIssues(issues: ImportIssue[]) {
  const rows = [
    ["Baris", "Kolom", "Kesalahan", "Perbaikan"],
    ...issues.map((issue) => [issue.row, issue.field, issue.message, correction(issue.message)]),
  ];
  const url = URL.createObjectURL(new Blob(["\uFEFF", rows.map((row) => row.map(csvCell).join(",")).join("\r\n")], {
    type: "text/csv;charset=utf-8",
  }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "hasil-validasi-karyawan.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function EmployeeImportDialog({
  organizations,
  initialOrganization,
  onClose,
  onImported,
}: {
  organizations: Array<{ id: string; name: string }>;
  initialOrganization: string;
  onClose: () => void;
  onImported: (count: number) => void;
}) {
  const [organization, setOrganization] = useState(initialOrganization);
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [finished, setFinished] = useState(false);
  const [partial, setPartial] = useState(false);
  const [error, setError] = useState("");
  const request = useMutation({
    mutationFn: async (commit: boolean) => {
      if (!file || !organization) throw new Error("Pilih organisasi dan file CSV atau XLSX.");
      const form = new FormData();
      form.set("file", file);
      if (commit) form.set("atomic", String(!partial));
      return api.post<ImportResult>(commit ? endpoints.employees.import : endpoints.employees.validateImport,
        undefined, { params: { organization_id: organization }, form });
    },
    onSuccess: (response, commit) => {
      setResult(response);
      setFinished(commit && response.created > 0);
      if (commit && response.created > 0) onImported(response.created);
    },
    onError: (failure) => {
      setResult(null);
      setError(failure.message);
    },
  });

  function resetResult() {
    setResult(null);
    setFinished(false);
    setPartial(false);
    setError("");
  }

  const canCommit = !finished && result != null && result.valid_rows > 0 && (partial || result.invalid_rows === 0);

  return (
    <Dialog open onOpenChange={(open) => { if (!open && !request.isPending) onClose(); }}>
      <DialogContent className="max-h-[90dvh] max-w-3xl overflow-y-auto">
        <DialogTitle>Impor karyawan</DialogTitle>
        <DialogDescription>Isi template, validasi data, lalu konfirmasi penyimpanan profil ke organisasi tujuan.</DialogDescription>

        <div className="flex flex-col gap-2">
          <div>
            <Button type="button" variant="outline" onClick={async () => {
              try {
                await apiDownload(endpoints.employees.importTemplate, {}, "template-impor-karyawan.csv");
              } catch (failure) {
                setError(failure instanceof Error ? failure.message : "Template gagal diunduh.");
              }
            }}>
              <Download className="size-4" aria-hidden="true" /> Unduh template CSV
            </Button>
            <Button type="button" variant="outline" onClick={async () => {
              try { await apiDownload(endpoints.employees.importTemplate, {xlsx:true}, "template-karyawan.xlsx"); }
              catch { setError("Template Excel gagal diunduh."); }
            }}>Unduh template Excel</Button>
          </div>
          <p className="text-sm text-muted-foreground">
            Gunakan satu lembar XLSX tanpa rumus atau CSV UTF-8 dengan pemisah koma. Isi nomor dan nama karyawan, gunakan YYYY-MM-DD untuk tanggal, serta gunakan kode divisi, jabatan, dan lokasi yang aktif. Pisahkan beberapa lokasi dengan |. Lokasi pertama menjadi lokasi utama.
          </p>
          <p className="text-sm text-muted-foreground">
            Isi lini layanan dengan security, cleaning, atau manpower. Kolom kosong dan template lama memakai security. Akun login dibuat melalui Akun dan Hak Akses setelah impor.
          </p>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium" htmlFor="import-organization">Organisasi tujuan</label>
            <Select id="import-organization" value={organization} disabled={request.isPending} onChange={(event) => {
              setOrganization(event.target.value);
              resetResult();
            }}>
              <option value="">Pilih organisasi</option>
              {organizations.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium" htmlFor="import-file">File karyawan</label>
            <Input id="import-file" type="file" accept=".csv,.xlsx,text/csv" disabled={request.isPending} onChange={(event) => {
              const selected = event.target.files?.[0] ?? null;
              resetResult();
              setFile(selected);
              if (selected && !/[.](csv|xlsx)$/i.test(selected.name)) {
                setError("Pilih file CSV atau XLSX.");
                setFile(null);
              }
            }} />
          </div>
        </div>
        {error && <Alert variant="destructive">{error}</Alert>}
        {result && <div className="space-y-3" aria-live="polite">
          <p className="text-sm font-medium">
            {finished ? `${result.created} profil berhasil diimpor.` :
              `${result.total_rows} baris · ${result.valid_rows} valid · ${result.invalid_rows} perlu diperbaiki`}
          </p>
          {result.invalid_rows > 0 && <>
            <Alert variant="warning">Profil yang sudah ada tidak ditimpa. {finished ? "Perbaiki dan unggah ulang hanya baris gagal." : "Secara bawaan semua baris harus valid."}</Alert>
            {!finished && result.valid_rows > 0 && <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={partial} disabled={request.isPending} onChange={e => setPartial(e.target.checked)} />
              Simpan hanya baris valid dan pisahkan baris gagal
            </label>}
            {result.retry_csv && <div className="space-y-1">
              <Button type="button" onClick={() => {
                const url = URL.createObjectURL(new Blob(["\uFEFF", result.retry_csv!], { type: "text/csv;charset=utf-8" }));
                const link = document.createElement("a");
                link.href = url;
                link.download = "karyawan-perlu-perbaikan.csv";
                link.click();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
              }}>Unduh CSV baris gagal ({result.invalid_rows})</Button>
              <p className="text-sm">File berisi data pribadi. Periksa tanda petik pelindung rumus dan kolom berlebih pada file asal sebelum mengunggah ulang.</p>
            </div>}
            <div className="max-h-52 overflow-auto rounded-md border">
              <table className="w-full text-left text-sm">
                <thead><tr className="border-b"><th scope="col" className="p-2">Baris</th><th scope="col" className="p-2">Kolom</th><th scope="col" className="p-2">Perbaikan</th></tr></thead>
                <tbody>{result.errors.slice(0, 50).map((issue, index) => <tr className="border-b last:border-0" key={index}>
                  <td className="p-2">{issue.row}</td><td className="p-2">{fieldLabels[issue.field] ?? issue.field}</td><td className="p-2">{correction(issue.message)}</td>
                </tr>)}</tbody>
              </table>
            </div>
            <Button type="button" variant="outline" onClick={() => downloadIssues(result.errors)}>Unduh semua kesalahan</Button>
          </>}
          {result.preview?.length > 0 && <div className="max-h-64 overflow-auto rounded-md border">
            <table className="w-full text-left text-sm">
              <caption className="p-2 text-left font-medium">{finished ? "Hasil per baris" : "Pratinjau perubahan"}</caption>
              <thead><tr className="border-b"><th scope="col" className="p-2">Baris</th><th scope="col" className="p-2">Nomor</th><th scope="col" className="p-2">Nama</th><th scope="col" className="p-2">Lini layanan</th><th className="p-2" scope="col">Hasil</th></tr></thead>
              <tbody>{result.preview.map((item) => <tr key={item.row} className="border-b last:border-0">
                <td className="p-2">{item.row}</td><td className="p-2">{item.employee_number}</td>
                <td className="p-2">{item.full_name}</td><td className="p-2">{item.service_line}</td>
                <td className="p-2">{({created:"Tersimpan",new:"Profil baru",conflict:"Nomor terdaftar",invalid:"Tidak valid",failed:"Gagal disimpan"} as Record<string,string>)[item.outcome]}
                  {!!item.differences?.length && <p>Berbeda · {item.differences.map(key => (fieldLabels[key] ?? key) + (item.changes?.[key] ? " " + item.changes[key].join(" → ") : "")).join(", ")}</p>}</td>
              </tr>)}</tbody>
            </table>
          </div>}
        </div>}

        <div className="flex flex-wrap justify-end gap-2">
          <Button type="button" variant="outline" disabled={request.isPending} onClick={onClose}>
            {finished ? "Selesai" : "Tutup"}
          </Button>
          {!finished && <Button type="button" variant={canCommit ? "outline" : "default"}
            disabled={!organization || !file || request.isPending} onClick={() => {
              resetResult();
              request.mutate(false);
            }}>
            {request.isPending && request.variables === false ? "Memvalidasi…" : file?.name.toLowerCase().endsWith(".xlsx") ? "Validasi Excel" : "Validasi CSV"}
          </Button>}
          {canCommit && <Button type="button" disabled={request.isPending} onClick={() => {
            setError("");
            request.mutate(true);
          }}>
            {request.isPending ? "Mengimpor…" : `Impor ${result.valid_rows} karyawan`}
          </Button>}
        </div>
      </DialogContent>
    </Dialog>
  );
}
