# Tugas Cleaning hilang setelah tengah malam

Status: needs-triage

Prioritas — Tinggi

## Skenario dan dampak

Buat shift 22.00–06.00 bertanggal Senin. Buka ulang aplikasi Selasa 01.00. Kedua layar meminta Selasa, API menyaring tanggal roster secara persis. Pada layar yang tetap terbuka, ringkasan juga menyaring aktivitas Selasa berdasarkan tanggal kalender.

## Bukti kode

- `mobile/lib/features/cleaning/presentation/cleaning_screen.dart:35,97`
- `mobile/lib/features/cleaning/presentation/cleaning_daily_report_screen.dart:38,72–90,126`
- `app/cleaning/service.py:1163`
- `app/schedules/services/shift_matrix_service.py:193`

## Usulan dan kriteria penerimaan

Pakai tanggal penugasan aktif dan kelompokkan aktivitas berdasarkan penugasan. Pastikan tugas Senin dan aktivitas 01.00 muncul sampai shift berakhir tanpa memasukkan tugas lain.

## Comments

Perbaikan lokal sudah diterapkan. Dashboard pribadi memakai tanggal roster aktif. Laporan memasukkan aktivitas dalam rentang shift meski melewati tengah malam.
