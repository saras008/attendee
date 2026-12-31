import { useState } from "react";
import { Button } from "@/components/ui/button";
import { SERVICE_LINE_LABELS, STATUS_OPTIONS } from "./model";

export const columns = {
  organization: "Organisasi", service: "Layanan", post: "Pos atau area",
  late: "Keterlambatan", duration: "Durasi Kerja", verification: "Verifikasi",
};

export const sorts = {
  "attendance_date:desc": "Tanggal terbaru", "attendance_date:asc": "Tanggal terlama",
  "employee_name:asc": "Nama A–Z", "employee_name:desc": "Nama Z–A",
  "actual_check_in:asc": "Masuk paling awal", "actual_check_out:desc": "Pulang paling akhir",
  "actual_work_minutes:desc": "Durasi terpanjang", "actual_work_minutes:asc": "Durasi terpendek",
};

export type ViewOptions = {
  hidden: string[];
  status: string;
  exception: string;
  duration: string;
  service: string;
  sort: string;
  size: number;
};

function valid(view: ViewOptions) {
  return Array.isArray(view.hidden) && view.hidden.every(key => typeof key === "string" && Object.hasOwn(columns, key))
    && STATUS_OPTIONS.some(option => option.value === view.status)
    && ["", "outside_geofence", "poor_gps_accuracy", "invalid_gps_evidence"].includes(view.exception)
    && ["", "early_departure", "work_shortfall"].includes(view.duration)
    && typeof view.service === "string" && (!view.service || Object.hasOwn(SERVICE_LINE_LABELS, view.service))
    && typeof view.sort === "string" && Object.hasOwn(sorts, view.sort)
    && [10, 25, 50, 100].includes(view.size);
}

export function ViewSettings({ storageKey, view, apply, matrix, onColumns }: {
  storageKey: string;
  view: ViewOptions;
  apply: (options: ViewOptions) => void;
  matrix: boolean;
  onColumns: (hidden: string[]) => void;
}) {
  const [notice, setNotice] = useState("");
  function save() {
    try {
      localStorage.setItem(storageKey, JSON.stringify(view));
      setNotice("Tampilan disimpan di peramban ini.");
    } catch {
      setNotice("Penyimpanan peramban tidak tersedia.");
    }
  }
  function restore() {
    try {
      const raw = localStorage.getItem(storageKey);
      if (!raw) return setNotice("Belum ada tampilan tersimpan.");
      const saved = JSON.parse(raw);
      if (!valid(saved)) return setNotice("Simpan ulang tampilan dengan pilihan yang tersedia.");
      apply(saved);
      setNotice("Tampilan tersimpan diterapkan.");
    } catch {
      setNotice("Tampilan tersimpan tidak dapat dibaca.");
    }
  }
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">{matrix ? "Filter tersimpan" : "Kolom dan filter tersimpan"}</summary>
      {!matrix && <fieldset className="my-3 flex flex-wrap gap-3">
        <legend className="mb-1 text-xs">Kolom tambahan</legend>
        {Object.entries(columns).map(([key, label]) => (
          <label key={key} className="flex items-center gap-2">
            <input type="checkbox" checked={!view.hidden.includes(key)} onChange={event =>
              onColumns(event.target.checked ? view.hidden.filter(k => k !== key) : [...view.hidden, key])} />
            {label}
          </label>
        ))}
      </fieldset>}
      <p className="my-2 text-xs text-slate-600">Simpan layanan, status, pengecualian, urutan, jumlah baris dan kolom. Lokasi, tanggal dan pencarian tetap mengikuti pilihan saat ini.</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" onClick={save}>Simpan tampilan</Button>
        <Button size="sm" variant="outline" onClick={restore}>Terapkan tampilan</Button>
        <span role="status">{notice}</span>
      </div>
    </details>
  );
}
