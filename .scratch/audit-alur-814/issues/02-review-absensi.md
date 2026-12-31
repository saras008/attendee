# Tautan tinjauan absensi membuka cuti

Status: needs-triage

Prioritas — Tinggi

## Skenario dan dampak

Buka detail absensi pending lalu klik Buka alur persetujuan. Tujuan /leave hanya mengambil pengajuan cuti. ID absensi tidak ikut. Koreksi atas ringkasan awal, web yang diperiksa hanya memantau absensi.

## Bukti kode

- `frontend/src/app/(portal)/attendance/live/attendance-detail-dialog.tsx:87–90`
- `frontend/src/app/(portal)/leave/page.tsx:85–105`
- `app/attendance/api.py:278,352`
- `mobile/lib/app/router/app_router.dart:147`

## Usulan dan kriteria penerimaan

Arahkan ke tinjauan absensi yang sesuai hak pengguna atau jelaskan langkah di mobile bila web memang hanya untuk pemantauan. Uji bahwa tindakan ini tidak membuka cuti.

## Comments

Perbaikan lokal sudah diterapkan. Detail absensi mengarahkan petugas berwenang ke Review Absensi di beranda mobile. Web tetap untuk pemantauan.
