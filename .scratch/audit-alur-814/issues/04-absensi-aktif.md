# Mobile melewatkan absensi bertanggal besok

Status: needs-triage

Prioritas — Sedang

## Skenario dan dampak

Gunakan shift 00.00 yang mengizinkan masuk dini. Setelah check-in diterima 23.50 dengan tanggal tugas besok, buka ulang layar. Filter kemarin hingga hari ini menyingkirkan record aktif. Tombol masuk tersedia lagi dan kartu istirahat meminta masuk dahulu. Tombol pulang tetap tersedia.

## Bukti kode

- `app/attendance/repositories.py:151–165,183–207,392–395`
- `app/attendance/services/session_service.py:59`
- `mobile/lib/features/attendance/data/attendance_repository_impl.dart:182–199`
- `mobile/lib/features/attendance/presentation/attendance_screen.dart:95,172–187`

## Usulan dan kriteria penerimaan

Gunakan status aktif dari server. Uji sebelum dan sesudah tengah malam serta setelah check-out.

## Comments

Perbaikan lokal sudah diterapkan. API menentukan record aktif dari jendela yang dipakai saat pulang. Mobile meminta active_only.
