# Penutupan audit tiket 01 · 31 Desember 2026

**Audit selesai untuk inventaris dan reproduksi. Dua P0 yang ditemukan sudah lulus uji ulang lokal. Rilis tetap ditahan.** Penilaian mencakup 37 halaman dan 10 kasus lama. Status ini berlaku untuk salinan kerja berdasarkan 0bab090 dengan perubahan lokal. Persetujuan manusia, UAT, operasi tulis lengkap dan kesiapan infrastruktur tetap terbuka.

[Matriks Q203](../feature-audit.md) · [Navigasi awal](rute.md) · [Regresi 814](regresi.md) · [Temuan awal](hasil.md) · [Pelacak](../implementation-progress.md)

Dari 518 sel pemeriksaan terdapat 262 lulus pada sampel, 205 belum terbukti, 45 tidak berlaku dan 6 gagal. Enam kegagalan berasal dari tiga rute yang masing-masing gagal pada kolom Kosong dan Galat saat HTTP 503. Sel belum terbukti terbanyak menyangkut verifikasi produksi serta pengujian per operasi, termasuk jejak audit, validasi masukan dan isolasi organisasi.

## Hasil perbaikan

- [27](../issues/27-exit.md) · Perubahan status menjadi nonaktif, terminasi lewat edit profil dan penghapusan lunak menonaktifkan akun terkait dalam transaksi yang sama. Peladen menaikkan versi token, mencabut refresh dan mencatat audit akun. Akun lama yang masih aktif dengan profil tidak layak ditolak saat login, akses dan refresh. Pemulihan profil memerlukan aktivasi akun terpisah. Hak admin akun berlaku pada perubahan yang mencabut akses. Uji HR organisasi lain, admin lokasi dan pemilik akun membuktikan penolakan. Cuti tetap mengizinkan sesi.
- Bukti BFF memakai HR sintetis yang login melalui /api/auth/login. Sesi dan pencarian karyawan Sekuriti pada /offices/placements memberi 200. Setelah PATCH status oleh admin menghasilkan 200, /api/auth/session menghasilkan 401, upaya refresh ditolak dan jumlah cookie sa_access serta sa_refresh menjadi nol. Perangkat terdaftar tidak dapat memakai ulang tantangan login atau refresh. Uji historis menyimulasikan status terminated dengan akun yang masih aktif.
- [69](../issues/69-contract.md) · Lokasi menggunakan tanggal setempat untuk awal dan akhir inklusif, pemilihan kontrak utama dan layanan efektif. Kasus Asia/Jayapura mulai 30 hari mendatang menghasilkan tanpa_kontrak dan KPI 0 sebelum mulai, aktif dan 1 saat mulai, perpanjangan dan 1 pada hari terakhir, lalu tanpa_kontrak dan 0. Kontrak mendatang tetap tersimpan. Label tanpa_kontrak di sini berarti tidak ada kontrak yang berlaku hari itu.
- Tidak ada perubahan skema, migrasi, pengiriman eksternal atau penerapan produksi. Sebelum rilis, cocokkan akun historis dengan catatan HR serta periksa kewenangan pencabutan. Jangan memulihkan token lama saat rollback. Alih tugas, jadwal berhenti di masa depan, versi amandemen dan riwayat komersial tetap mengikuti tiket 27 dan 69.

## Pengujian ulang

| Kelompok berurutan | Hasil | Lingkup |
|---|---|---|
| Akses awal | 36/36 | Isolasi tenant, audit, portal klien, Driver, cadangan foto dan basis data |
| Perbaikan awal | 25/25 | Karyawan, akun dan kontrak |
| Sesi dan perangkat | 33/33 | Perangkat, penempatan, profil, Phase 6 dan keamanan web |
| Regresi lanjutan | 17/17 | Antrean 101 baris, jam 23.50, isolasi dan audit |
| Setelah pemeriksaan akun historis | 21/21 | Lima kasus status karyawan, perangkat, sesi web, akun dan batas kontrak |
| Sesi lintas browser dan perangkat | 11/11 | Migrasi sesi, penggantian perangkat, akses enam peran dan autentikasi web |
| Vitest dan TypeScript | 204/204 dan lulus | Ekspor PDF memeriksa dua tahap verifikasi dan penolakan |
| Playwright Chromium | 21/23 | Rekap kembali lulus di desktop dan mobile. Dua perbedaan gambar logo desktop tetap terbuka di [107](../issues/107-pipeline.md). |

Total 105 kasus Pytest berbeda dalam enam kelompok, sebagian dijalankan berulang pada tahap berbeda. Setiap kelompok menggunakan PostGIS sementara tersendiri. Jalankan ulang dengan fixture terisolasi sesuai AGENTS.md. Berkas kunci meliputi tests/test_employees.py, tests/test_device_proofs.py, tests/test_site_clients_api.py dan tests/test_attendance_api.py. Tidak ada pemulihan cadangan produksi. Uji cadangan basis data memakai autentikator simulasi WebAuthn dan arsip sementara. Build standalone untuk pemeriksaan peramban berasal dari audit awal sebelum perubahan teks bantuan kontrak. Playwright dijalankan ulang pada kode web terbaru dengan Webpack dan acuan asli.

Lint selesai tanpa galat dan menyisakan peringatan lama _reviewNow di editor kebijakan baris 90. Perbandingan gambar desktop terakhir menunjukkan semua piksel yang berbeda berada dalam area x 20–55 dan y 14–49 pada kedua gambar. Acuan dan toleransi tidak diubah.

## Akses tambahan dan kondisi layar

Setelah 253 navigasi awal, 60 navigasi dengan hak khusus dan 102 navigasi dengan penundaan 510 ms memakai layanan lokal. Tabel berikut merangkum putaran 102. Super admin dan HR masing-masing mengunjungi 36 rute internal. Dua klien masing-masing mengunjungi 15 rute. Login publik dan akun tanpa izin sudah dicatat pada matriks awal. Tidak ditemukan exception halaman atau luapan horizontal pada putaran ini.

D berarti pesan pembatasan. Angka menggabungkan status GET selain sesi, notifikasi dan daftar cadangan global. Tanda — berarti tidak ada sampel modul atau rute di luar pilihan peran. Indikator memuat dideteksi dari teks, animasi dan atribut aksesibilitas. Kosong berarti teks kosong teramati sesudah respons. Deteksi ini terbatas pada halaman dan membutuhkan pemeriksaan terpisah untuk setiap widget.

| Rute | Super admin | HR | Klien Sekuriti | Klien Driver | Memuat | Teks kosong |
|---|---|---|---|---|---|---|
| / | 200 | 200 | — | — | Ya | — |
| /announcements | 200 | 200 | — | — | Ya | Ya |
| /attendance-policies | 200 | 200 | — | — | Ya | — |
| /attendance-policies/editor | 200 | 200 | — | — | Ya | — |
| /attendance/live | 200 | 200 | — | — | Ya | Ya |
| /audit | 200 | D | — | — | Ya | — |
| /audit-logs | 200 | D | — | — | Ya | — |
| /cleaning/areas | 200 | 200 | — | — | Ya | Ya |
| /client-portal | 200 | 200 | D | D | Ya | — |
| /dashboard | 200 | 200 | — | — | Ya | — |
| /database-backups | 403 | D | D | D | Ya | — |
| /driver | 200 | 200 | D | D | Ya | Ya |
| /driver/dashboard | D | 200 | D | D | Ya | — |
| /driver/journeys | D | 200 | D | D | Ya | — |
| /driver/monitor | D | 200 | D | D | Ya | — |
| /driver/placements | 200 | 200 | D | D | Ya | Ya |
| /driver/portal | D | D | D | 200 | Ya | Ya |
| /driver/reports | 200 | 200 | D | 200 | Ya | Ya |
| /driver/scheduling | 200 | 200 | D | D | Ya | Ya |
| /driver/vehicles | 200 | 200 | D | D | Ya | Ya |
| /employees | 200 | 200 | — | — | Ya | Ya |
| /employees/[id] | 200 | 200 | D | D | Ya | — |
| /leave | 200 | 200 | — | — | Ya | Ya |
| /offices | 200 | 200 | — | — | Ya | — |
| /offices/placements | — | — | D | D | — | — |
| /patrol/monitoring | 200 | 200 | — | — | Ya | — |
| /patrol/routes | 200 | 200 | — | — | Ya | Ya |
| /photo-backups | 200 | D | D | D | — | — |
| /reports | 200 | 200 | 200 | 200, 403 | Ya | Ya |
| /schedules | 200 | 200 | — | — | Ya | Ya |
| /settings | 200 | 200 | — | — | Ya | — |
| /shift-templates | 200 | 200 | — | — | Ya | Ya |
| /storage-settings | 200 | D | — | — | Ya | — |
| /structure | 200 | 200 | — | — | Ya | Ya |
| /system-health | 200 | D | — | — | Ya | Ya |
| /users | 200 | 200 | — | — | Ya | — |

## Keputusan untuk respons campuran

- Database cadangan menolak sesi tanpa passkey. test_web_permissions_and_restore menunjukkan jalur yang diizinkan. /photo-backups berhasil dengan admin pada daftar izin.
- Klien Sekuriti mendapat 200 untuk overview. Klien khusus Driver mendapat 200 untuk /driver/portal dan laporan Driver, sedangkan /reports memanggil overview umum yang memberi 403. Periksa pengalihan melalui [74](../issues/74-drivergate.md). Pertahankan pembatasan server.
- /client-portal tetap dialihkan pada build tanpa pratinjau. /driver/dashboard mengarah ke monitor ketika hak tersedia. Editor kebijakan dan tinjauan foto tetap memerlukan penyesuaian tampilan terhadap 403 pada peran terbatas.
- Tiga tampilan kosong semu saat 503 tetap terbuka di [16](../issues/16-table.md), [22](../issues/22-placement.md) dan [56](../issues/56-patrol.md). Sel B dalam matriks menunjukkan batas bukti. Pengujian Fase 1 belum dimulai.
