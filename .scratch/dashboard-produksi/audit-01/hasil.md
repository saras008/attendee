# Fase 0 · Audit tiket 01

**Arsip pengujian awal.** Lihat [hasil terbaru dan perbaikan P0](verifikasi.md).

**Tahan rilis.** Inventaris mencakup 37 halaman dan 10 regresi lama. Dua skenario P0 gagal. Peninjauan akses dan operasi tulis masih terbuka.

[Per rute dan per peran](rute.md) · [14 aspek Q203](../feature-audit.md) · [Pengujian](pengujian.md) · [Regresi](regresi.md) · [Tiket 01](../issues/01-audit.md)

## Temuan yang dapat diulang

| Prioritas dan tindak lanjut | Langkah dengan data sintetis | Aktual | Syarat lulus ulang |
|---|---|---|---|
| P0 [27](../issues/27-exit.md) | Masuk sebagai karyawan, baca GET /api/v1/auth/me, lalu admin mengubah status lewat PATCH /api/v1/employees/{id}/status menjadi inactive dengan employment_status terminated. Ulangi GET memakai sesi lama. | 200 sebelum, PATCH 200, GET tetap 200. Periksa app/services/employee_service.py sekitar baris 511. | Sesi lama ditolak 401/403. Uji juga refresh dan perangkat. Belum ada bukti sesi itu bisa menjalankan operasi bisnis atau membaca organisasi lain. |
| P0 [69](../issues/69-contract.md) | Buat satu kontrak yang mulai 30 hari mendatang pada organisasi kosong. Baca /api/v1/site-clients. | Status aktif dan kpis.active_client_count bernilai 1. Periksa app/site_clients/service.py sekitar baris 64 dan 134 yang memeriksa akhir masa berlaku. | Sebelum mulai, hitungan 0 dan status belum aktif. Periksa tanggal mulai, akhir dan hari sesudahnya pada zona organisasi. |
| P1 [16](../issues/16-table.md) | Buka /offices saat site-clients mengembalikan 503. | Pesan galat bersamaan dengan “Belum ada lokasi operasional”. | Hanya tampilkan kosong setelah sukses dengan hasil kosong. |
| P1 [56](../issues/56-patrol.md) | Buka /patrol/routes dan kembalikan 503 pada guard/routes. | “Belum ada rute patroli” tanpa penjelasan kegagalan. | Tampilkan galat, coba ulang, lalu tampilkan hasil server. |
| P1 [22](../issues/22-placement.md) | Pilih Security dan buka pemilih karyawan di /offices/placements saat employees gagal 503. | “No matches found” dari daftar pengganti kosong di entity-select.tsx. | Bedakan gagal, tanpa kecocokan dan sukses. Pertahankan pilihan pengguna saat mencoba ulang. |

## Batas bukti dan urutan verifikasi

Salinan kerja 31 Desember 2026 berbasis 0bab090 memuat perubahan lokal. Next.js standalone memakai mode produksi lokal. Pengujian memakai Chromium, FastAPI lokal, PostGIS sementara terpisah dan data sintetis. Tidak ada deploy, pemulihan cadangan nyata atau pengiriman eksternal. Tidak ada perubahan kode aplikasi atau skema. Peninjau manusia belum tercatat.

1. Ulangi dua kasus P0 setelah perbaikan. Pertahankan pengujian sesi lama dan kontrak masa depan sebagai regresi permanen.
2. Lengkapi akses positif memakai penugasan Driver, klien terpetakan, profil karyawan lintas lokasi dan operator cadangan berizin. Periksa 403 pada katalog editor untuk auditor dan klien, photo-reviews untuk auditor, database-backups dan driver-roster untuk super admin serta client-portal/overview untuk klien. Cocokkan dengan izin efektif sebelum mengubah UI. Editor menerima 200 untuk admin dan 403 untuk employee pada uji API terpisah.
3. Dalam build ini /client-portal menuju /dashboard. Periksa jalur klien melalui /reports serta konfigurasi pratinjau secara terpisah. Uji sesi nyata memakai login BFF lalu navigasi GET saja, tanpa MFA produksi, pembatasan laju produksi atau pengujian mutasi dari peramban.
4. Lengkapi sel B dengan dua organisasi, lokasi dan kontrak berbeda. Untuk tiap aksi tulis, uji masukan salah, simpan dengan peran sah, baca ulang dari sesi baru, periksa audit, lalu ulangi dari lingkup terlarang dan pastikan data tetap. Ikuti [02](../issues/02-scope.md) dan [88](../issues/88-env.md). Jangan gunakan basis data pengembangan atau produksi untuk fixture.
5. Perbaiki pengujian merah dan periksa ulang tampilan. Simulasikan jaringan lambat, sukses kosong, 503 dan pemulihan dengan data di dua ukuran layar. Lampirkan hasil per versi sebelum menutup tiket.
