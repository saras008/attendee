# 22 · Periode penempatan dan mutasi

31 Desember 2026 · Salinan kerja 0bab090 · Verifikasi lokal Codex. [Tiket](../issues/22-placement.md) · [Identitas](identitas.md) · [Profil](<../../../frontend/src/app/(portal)/employees/[id]/page.tsx>)

## Penggunaan

Sebelumnya perubahan lokasi langsung menimpa penempatan aktif tanpa lini waktu. Sekarang HR organisasi membuka Karyawan → Penugasan → Mutasi lokasi utama. Pilih lokasi aktif dan tanggal, periksa dampak, lalu konfirmasi. [API](../../../app/api/v1/endpoints/placements.py) memeriksa organisasi, akses pengelola, tanggal dan versi dampak. Pengguna lokasi saja tidak dapat menjadwalkan mutasi. Driver tetap melalui layanan kontrak khusus sesuai [ADR 0022](../../../docs/adr/0022-penempatan-driver-per-klien.md).

- Tanggal hari ini berlaku ketika disimpan. Tanggal mendatang dimulai pukul 00.00 zona organisasi. Tanggal lampau ditolak. Satu mutasi terjadwal per karyawan dapat dibatalkan sebelum diterapkan.
- [Pratinjau](../../../app/services/placement_service.py) mencakup penempatan saat ini, tujuan, atasan, kebijakan, penugasan dan rotasi, jadwal harian, roster, BKO, kebutuhan meninjau pengganti, kehadiran terbuka, tinjauan kehadiran tertunda dan pemberian akses eksplisit di lokasi lama. Konfirmasi memeriksa ulang data tersebut.
- Pemindahan permanen mengakhiri lokasi utama lama dan menjadikan tujuan sebagai lokasi utama. Lokasi tambahan lain dipertahankan. Untuk menjaga lokasi terdahulu sebagai tambahan gunakan pengaturan lokasi langsung. Penambahan, perubahan, penghapusan dan impor mencatat susunan lokasi pada saat perubahan. Awal periode termasuk dalam periode tersebut dan akhir periode adalah awal perubahan berikutnya. Pembatalan dan rencana yang tertahan tidak menutup periode aktif.
- Sejak [25](siklus-akses.md), peran khusus lokasi yang dilepas dicabut. Mutasi tidak memindahkan jadwal, atasan atau hak akses ke lokasi tujuan. Alur ini tidak mengatur perpindahan lintas organisasi, BKO otomatis atau pengembalian terjadwal untuk penugasan sementara.

## Operasi dan pemulihan

Proses API memeriksa antrean setiap 30 detik hingga 100 perubahan per putaran. Lokasi operasional diperbarui saat transaksi berhasil. Waktu penerapan dapat mundur apabila antrean panjang atau layanan terhenti. Pemeriksa mengunci perubahan dan profil, memeriksa ulang kewenangan pengaju dan dampak. Jika ada perubahan atau kehadiran terbuka, status menjadi perlu tinjauan ulang. Buat pratinjau baru setelah menyelesaikan hambatan. Kegagalan transaksi menggulung balik perubahan dan mencoba kembali pada putaran berikutnya. Jangan mengandalkan waktu tepat tanpa pemantauan antrean di staging.

[Migrasi 0099](../../../migrations/versions/0099_placement_changes.py) menambahkan riwayat awal dan indeks unik untuk mencegah dua lokasi utama. Riwayat sebelum migrasi tidak direkonstruksi. Bila data lama memuat beberapa lokasi utama, rekonsiliasi dahulu. Sebelum menurunkan skema, hentikan pekerja, amankan riwayat dan antrean, lalu cocokkan lokasi aktif. Downgrade menghapus riwayat dan tidak membalik mutasi yang telah diterapkan.

## Bukti

[Uji periode](../../../tests/test_placement_changes.py) menggunakan jam sintetis. Tepat sebelum pukul 00.00 WIB pada 1 April, lokasi lama tetap aktif. Setelah penerapan, lokasi tambahan tetap ada dan hanya satu lokasi utama berlaku. Kegagalan audit mengembalikan lokasi sebelumnya. Pengulangan tidak menggandakan perubahan. Periksa juga pembatalan, penolakan lintas organisasi, perubahan tujuan, hak lama serta penolakan ketika kehadiran masih terbuka. [Uji dashboard](../../../frontend/src/components/employees/placement-history.test.tsx) memeriksa pratinjau sebelum konfirmasi dan membedakan 503 dari hasil pencarian kosong.

```sh
scripts/test-isolated.sh tests/test_placement_changes.py tests/test_employees.py::test_employee_office_assignment_lifecycle tests/test_imports.py::test_valid_csv_import tests/test_imports.py::test_atomic_import_rolls_back_all_rows tests/test_driver_placements.py tests/test_account_eligibility.py
cd frontend
npm run typecheck
npm test
```

10 uji backend lulus pada PostGIS terisolasi. Setelah penambahan kasus absensi terbuka, keempat uji periode lulus saat diuji ulang. Migrasi 0099 berhasil diturunkan ke 0098 dan diterapkan kembali. Seluruh 215 uji antarmuka, pemeriksaan tipe dan lint lulus.
