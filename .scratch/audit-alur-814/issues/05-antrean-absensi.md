# Mobile hanya memuat 100 tinjauan terbaru

Status: needs-triage

Prioritas — Sedang

## Skenario dan dampak

Dengan 101 absensi pending pada tanggal berbeda, item tertua tidak bisa dipilih langsung. Mobile selalu meminta halaman pertama dan membuang total. Item dapat muncul setelah antrean menyusut.

## Bukti kode

- `app/attendance/api.py:278–285`
- `app/attendance/services/approval_service.py:372`
- `mobile/lib/features/attendance/data/attendance_repository_impl.dart:152–163`
- `mobile/lib/features/attendance/presentation/attendance_review_screen.dart:137`

## Usulan dan kriteria penerimaan

Sediakan halaman berikutnya dan urutan stabil dengan ID sebagai pembeda. Uji 101 data termasuk tanggal sama.

## Comments

Perbaikan lokal sudah diterapkan. Antrean diurutkan dengan ID sebagai pembeda dan mobile memuat seluruh halaman.
