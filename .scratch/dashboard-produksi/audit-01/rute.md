# Navigasi Chromium per peran

**Arsip pengujian awal.** Lihat [hasil terbaru dan perbaikan P0](verifikasi.md).

[Metode dan keputusan](hasil.md) · [Matriks Q203](../feature-audit.md)

Pada semua 37 rute anonim tujuan akhir adalah /login. Empat kolom peran memakai sesi BFF sungguhan dan API lokal. D berarti ada pesan pembatasan, O berarti pesan tersebut tidak terdeteksi. Angka adalah kode respons modul yang terlihat, tanda — berarti tidak ada panggilan modul yang teramati. O sendiri tidak membuktikan akses. Tujuan berbeda ditulis setelah panah.

Dua kolom terakhir memakai simulasi terpisah. Akun tanpa izin mendapat 403 untuk panggilan modul. Pada 360 px akun berizin luas menerima 503. Teks galat bisa berasal dari komponen lain pada halaman. Tidak ada exception halaman atau luapan dokumen pada 253 navigasi.

| No | Rute | Super admin | HR admin | Auditor | Client viewer | Tanpa izin | 503 pada 360 px |
|---|---|---|---|---|---|---|---|
| 1 | / | O 200 → /dashboard | O 200 → /dashboard | O 200 → /dashboard | D — → /dashboard | ditolak | teks galat |
| 2 | /announcements | O 200 | O 200 | D — | D — | ditolak | teks galat |
| 3 | /attendance-policies | O 200 | O 200 | D — | D — | ditolak | teks galat |
| 4 | /attendance-policies/editor | O 200 | O 200 | O 403 | O 403 | API 403 | teks galat |
| 5 | /attendance/live | O 200 | O 200 | O 200,403 | D — | ditolak | teks galat |
| 6 | /audit | O 200 | D — | O 200 | D — | ditolak | teks galat |
| 7 | /audit-logs | O 200 → /audit | D — → /audit | O 200 → /audit | D — → /audit | ditolak | teks galat |
| 8 | /cleaning/areas | O 200 | O 200 | D — | D — | ditolak | teks galat |
| 9 | /client-portal | O 200 → /dashboard | O 200 → /dashboard | O 200 → /dashboard | D — → /dashboard | ditolak | pengalihan |
| 10 | /dashboard | O 200 | O 200 | O 200 | D — | ditolak | teks galat |
| 11 | /database-backups | O 403 | D — | D — | D — | ditolak | teks galat |
| 12 | /driver | O 200 | D — | D — | D — | ditolak | teks galat |
| 13 | /driver/dashboard | D — | D — | D — | D — | ditolak | teks galat |
| 14 | /driver/journeys | D — | D — | D — | D — | ditolak | teks galat |
| 15 | /driver/monitor | D — | D — | D — | D — | ditolak | teks galat |
| 16 | /driver/placements | O 200 | D — | D — | D — | ditolak | teks galat |
| 17 | /driver/portal | D — | D — | D — | D — | ditolak | teks galat |
| 18 | /driver/reports | D — | D — | D — | D — | ditolak | teks galat |
| 19 | /driver/scheduling | O 200,403 | D — | D — | D — | ditolak | teks galat |
| 20 | /driver/vehicles | O 200 | D — | D — | D — | ditolak | teks galat |
| 21 | /employees | O 200 | O 200 | O 200 | D — | ditolak | teks galat |
| 22 | /employees/[id] | O 200 | O 200 | O 200 | D — | profil privat | teks galat |
| 23 | /leave | O 200 | O 200 | D — | D — | ditolak | teks galat |
| 24 | /login | publik | publik | publik | publik | — | — |
| 25 | /offices | O 200 | O 200 | O 200 | D — | ditolak | galat + kosong |
| 26 | /offices/placements | O — | O — | D — | D — | ditolak | kosong semu |
| 27 | /patrol/monitoring | O 200 | O 200 | D — | D — | ditolak | teks galat |
| 28 | /patrol/routes | O 200 | O 200 | D — | D — | ditolak | kosong semu |
| 29 | /photo-backups | D — | D — | D — | D — | ditolak | teks galat |
| 30 | /reports | O 200 | O 200 | O 200 | O 200,403 | ditolak | teks galat |
| 31 | /schedules | O 200 | O 200 | O 200 | D — | ditolak | teks galat |
| 32 | /settings | O 200 | O 200 | D — | D — | ditolak | teks galat |
| 33 | /shift-templates | O 200 | O 200 | O 200 | D — | ditolak | teks galat |
| 34 | /storage-settings | O 200 | D — | D — | D — | ditolak | teks galat |
| 35 | /structure | O 200 | O 200 | O 200 | D — | ditolak | teks galat |
| 36 | /system-health | O 200 | D — | D — | D — | ditolak | teks galat |
| 37 | /users | O 200 → /settings | O 200 → /settings | D — → /settings | D — → /settings | ditolak | teks galat |

## Permintaan modul yang teramati

Awalan /api/backend dihilangkan. Kode digabung antarperan dan percobaan ulang. Respons 403 perlu dibaca bersama peran pada tabel di atas.

| Rute | GET dan status |
|---|---|
| / | /admin/dashboard/summary 200 |
| /announcements | /announcements 200 · /offices 200 |
| /attendance-policies | /admin/attendance-policies/catalog 200 · /admin/attendance-policies/notices 200 |
| /attendance-policies/editor | /admin/attendance-policies/catalog 200,403 |
| /attendance/live | /admin/dashboard/summary 200 · /attendance/records 200 · /offices 200 · /photo-reviews 200,403 |
| /audit | /audit-logs 200 |
| /audit-logs | /audit-logs 200 |
| /cleaning/areas | /cleaning/areas 200 · /offices 200 |
| /client-portal | /admin/dashboard/summary 200 |
| /dashboard | /admin/dashboard/summary 200 |
| /database-backups | /admin/database-backups 403 |
| /driver | /driver/organizations 200 |
| /driver/dashboard | — |
| /driver/journeys | — |
| /driver/monitor | — |
| /driver/placements | /driver/organizations 200 |
| /driver/portal | — |
| /driver/reports | — |
| /driver/scheduling | /driver/organizations/[id]/driver-roster 403 · /roster/bko/shifts 200 · /roster/posts 200 · /shift-matrix 200 · /shift-matrix/destinations/[id] 200 · /shift-matrix/exceptions/[id] 200 · /shift-matrix/offices 200 · /shift-matrix/policy/[id] 200 |
| /driver/vehicles | /driver/organizations 200 |
| /employees | /employees 200 · /employees/overview 200 |
| /employees/[id] | /admin/roles 200 · /employees/[id] 200 · /employees/[id]/account 200 · /employees/[id]/offices 200 |
| /leave | /leave/requests 200 |
| /offices | /site-clients 200 |
| /offices/placements | — |
| /patrol/monitoring | /guard/monitoring/rounds 200 · /guard/monitoring/summary 200 · /guard/scans 200 |
| /patrol/routes | /guard/route-assignments 200 · /guard/routes 200 |
| /photo-backups | — |
| /reports | /admin/dashboard/summary 200 · /client-portal/overview 403 · /offices 200 · /organizations 200 |
| /schedules | /shift-matrix 200 · /shift-matrix/destinations/[id] 200 · /shift-matrix/exceptions/[id] 200 · /shift-matrix/offices 200 · /shift-matrix/policy/[id] 200 |
| /settings | /admin/users 200 |
| /shift-templates | /admin/shifts 200 · /admin/shifts/review 200 · /admin/shifts/sites 200 · /organizations 200 |
| /storage-settings | /admin/storage-settings 200 |
| /structure | /departments 200 · /organizations 200 |
| /system-health | /admin/system-health 200 |
| /users | /admin/users 200 |
