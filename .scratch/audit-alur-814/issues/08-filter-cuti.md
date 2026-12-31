# Detail dari dashboard mengabaikan filter cuti

Status: needs-triage

Prioritas — Sedang

## Skenario dan dampak

Buka pengajuan pending dari dashboard lalu pilih Ditolak. Data terpilih selalu disisipkan di urutan pertama walau status berbeda. Setelah keputusan, item final juga bisa tetap berada di antrean pending.

## Bukti kode

- `frontend/src/app/(portal)/leave/page.tsx:71–76,94–98,127–128,144`
- `frontend/src/app/(portal)/dashboard/leave-queue.tsx`

## Usulan dan kriteria penerimaan

Pisahkan detail terpilih dari tabel atau cek kecocokan filter. Uji perubahan tab dan keputusan HR dari tautan dashboard.

## Comments

Perbaikan lokal sudah diterapkan. Tautan dashboard hanya menyematkan baris yang sesuai filter aktif.
