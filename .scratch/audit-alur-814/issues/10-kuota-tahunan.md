# Semua hari cuti lintas tahun dibebankan ke tahun mulai

Status: needs-triage

Prioritas — Kebijakan

## Skenario dan dampak

Pilih 31 Desember sampai 2 Januari. Jika saldo cukup, ketiga hari masuk tahun pertama, nol pada tahun kedua. Jika saldo tersisa satu hari pada tahun pertama, pengajuan ditolak walau tahun kedua cukup. Mobile meminta saldo tahun berjalan.

## Bukti kode

- `app/leave/schemas.py:16–26`
- `app/leave/service.py:53–65,109–115`
- `mobile/lib/features/leave/presentation/leave_screen.dart:44–48,252`
- `mobile/lib/features/leave/data/leave_providers.dart:29`

## Usulan dan kriteria penerimaan

Konfirmasi aturan HR sebelum mengubah perhitungan. Uji pembagian per tahun atau larangan rentang lintas tahun sesuai keputusan, termasuk pembatalan.

## Comments

Perbaikan lokal sudah diterapkan. Asumsi implementasi menempatkan setiap hari pada tahun kalender masing-masing. Perhitungan berlaku pula untuk data lama tanpa mengubah baris tersimpan. Kebijakan perlu dikonfirmasi HR.
