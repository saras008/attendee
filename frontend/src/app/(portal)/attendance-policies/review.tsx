import { Alert } from "@/components/ui/feedback";
import { RuleTable } from "./rule-table";
import type { Impact } from "./policy";

export function Review({ review: r }: { review: Impact }) {
  return (
    <>
      <div className="grid grid-cols-3 divide-x rounded-lg border py-4 text-center text-xs">
        {[
          [r.offices.length, "Lokasi"],
          [r.employees, "Personel"],
          [r.shifts, "Shift mendatang"],
        ].map(([n, label]) => (
          <div key={label}>
            <strong className="block text-2xl">{n}</strong>
            {label}
          </div>
        ))}
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer text-blue-700">Lihat lokasi terdampak</summary>
        <p className="mt-2">{r.offices.join(", ") || "Belum ada lokasi aktif."}</p>
      </details>
      <p className="text-xs text-slate-500">
        Personel dihitung satu kali jika aturan efektif berubah pada awal periode atau pada penugasan
        mendatang. Jumlah shift hanya mencakup penugasan mendatang dalam periode ini.
      </p>
      {r.missing_base && <Alert variant="warning">Kebijakan dasar belum tersedia pada tanggal ini.</Alert>}
      {r.conflicts.length > 0 && (
        <Alert variant="warning">
          Periode bertumpang tindih dengan {r.conflicts.join(", ")}. Sesuaikan periode atau siapkan
          penggantian sebelum penerbitan.
        </Alert>
      )}
      {r.risks.length > 0 && (
        <Alert variant="warning">Memerlukan persetujuan kedua — {r.risks.join(", ")}.</Alert>
      )}

      <RuleTable rules={r.after.rules} previous={r.before.rules} effective={r.after} />
    </>
  );
}
