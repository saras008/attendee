# Tinjauan implementasi absensi Driver

> Untuk mode outsourcing, gunakan [spesifikasi Driver](driver-outsourcing.md) dan [ADR 0023](adr/0023-driver-outsourcing.md). Ketentuan kendaraan, perjalanan dan cadangan di bawah berlaku untuk mode lama.


[Spesifikasi bisnis](absensi-driver.md) memuat rancangan awal dan keputusan tambahan mengenai penempatan per klien. Kriteria berikut melengkapi delapan tahap implementasi. Detail teknis berikut menjadi acuan pengujian.

## Kriteria penerimaan penempatan dan navigasi

- Periksa delapan tab menu Driver sesuai izin dan aktivasi layanan. Di Portal Klien, uji tab Driver untuk klien dengan layanan Driver saja dan klien dengan beberapa layanan. Batasi juga daftar pengemudi dan kendaraan ke penempatan klien tersebut.
- Untuk klien A dengan tiga cabang, izinkan dua cabang yang terdaftar dalam penempatan dan tolak cabang ketiga. Uji pengganti dari cadangan A serta penolakan pengganti dari B. Pastikan driver internal dapat bekerja tanpa kontrak klien.
- Tolak mutasi tanpa persetujuan HR atau dengan periode tumpang tindih. Setelah mutasi dari A ke B berlaku, pastikan riwayat A tetap terkait A dan tidak terlihat oleh B.

- Uji driver klien tanpa penempatan, dengan penempatan mendatang, dan dengan penempatan kedaluwarsa. Server harus menolak absen masuk, penerimaan order, dan awal perjalanan meskipun HR mengizinkan kerja tanpa jadwal. Uji juga driver internal tanpa kontrak dan driver dengan penempatan aktif.
- Saat mutasi berlaku, uji order menunggu dan order yang sudah diterima tetapi belum dimulai. Pastikan supervisor asal menerima pemberitahuan, driver lama tidak dapat memulai perjalanan, dan pengalihan hanya diizinkan kepada pengganti yang memenuhi syarat di klien asal.

## Kriteria penerimaan operasional

- Uji shift tetap, fleksibel, dan panggilan sesuai penempatan. Periksa GPS dan verifikasi wajah saat masuk dan pulang di keempat mode. Shift penuh yang seluruhnya standby tetap menghasilkan kehadiran dan jam kerja sesuai jadwal setelah pengurangan istirahat.
- Izinkan pergantian kendaraan yang sah untuk klien A. Tolak kendaraan klien B dan kendaraan sementara tanpa izin A, termasuk saat luring.
- Pastikan order PIC klien A sampai langsung ke pengemudi A dan dapat dikelola supervisor. Tolak order dan konfirmasi lembur di luar cakupan PIC melalui server.
- Untuk penempatan klien, tolak verifikasi sebelum konfirmasi PIC dan persetujuan HR sebelum verifikasi. Hanya durasi yang disetujui HR masuk penggajian.
- Saat mutasi jatuh tempo, uji perjalanan aktif dan kondisi sudah selesai berkendara tetapi belum absen pulang. Keduanya menunda mutasi. Pastikan lembur periode lama tetap ditangani klien asal.
- Uji order dari kedua peran PIC. Tolak order Viewer dan konfirmasi lembur oleh Viewer atau PIC Operasional, termasuk melalui permintaan langsung ke API.
- Uji pengingat 24 jam dan eskalasi 48 jam hanya selama menunggu PIC Utama. Keduanya tidak meloloskan pengajuan ke verifikasi. Untuk driver internal, langsung teruskan ke supervisor tanpa notifikasi PIC.
- Tolak perjalanan spontan tanpa tujuan, keperluan, kendaraan, atau pemberi instruksi. Uji penggantian kendaraan rusak sebelum dan sesudah supervisor menyetujui kendaraan sementara. Izin untuk A tidak berlaku bagi B.

- Tolak penolakan lembur tanpa alasan. Setelah koreksi dan pengajuan ulang, periksa riwayat versi dan pastikan verifikasi supervisor menunggu konfirmasi PIC Utama atas versi terbaru.
- Uji izin kendaraan sementara pada shift lintas tengah malam. Izin tetap berlaku di periode yang sama dan berakhir saat absen pulang. Pada periode berikutnya, uji penolakan tanpa izin baru serta penerimaan setelah persetujuan baru atau pendaftaran permanen untuk klien terkait.

## Alur kerja

Uji [penempatan tetap](adr/0022-penempatan-driver-per-klien.md) dengan dua klien aktif di lokasi yang sama. Untuk driver klien A, pastikan server menolak order, BKO, dan perjalanan klien B, termasuk saat sinkronisasi perjalanan offline. Pastikan perjalanan yang sah untuk A tetap dapat dicatat.

```mermaid
flowchart TD
  A[Absen masuk] --> V{Driver internal atau penempatan klien aktif?}
  V -->|Tidak| W[Blokir masuk hingga HR mengaktifkan penempatan]
  V -->|Ya| B{Ada penugasan?}
  B -->|Ya| C[Validasi wajah dan GPS sesuai kebijakan]
  B -->|Tidak| D{HR mengizinkan kerja tanpa jadwal?}
  D -->|Ya| E[Siapkan penugasan fleksibel] --> C
  D -->|Tidak| F[Minta penjadwalan]
  C -->|Lolos| T[Catat masuk dan simpan penugasan] --> G[Standby]
  C -->|Gagal| U[Tampilkan alasan dan opsi koreksi]
  G --> H[Order diterima atau perjalanan spontan]
  H --> I{Penempatan, SIM, kendaraan dan bukti valid?}
  I -->|Tidak| G
  I -->|Ya| J[Mengemudi]
  J -->|Mulai menunggu| K[Menunggu penumpang]
  K -->|Lanjutkan| J
  J --> L[Selesai dengan bukti akhir]
  J --> M[Terhenti dengan bukti kejadian]
  K --> M
  M --> N[Beritahu supervisor] --> G
  L --> G
  G --> O[Absen pulang dengan wajah dan GPS]
  O --> P[Rekap jam dan evaluasi lembur]
  P -->|Pengajuan lembur driver klien| PIC[Konfirmasi PIC Utama]
  PIC -->|Ditolak dengan alasan| X[Simpan riwayat dan kembalikan ke driver]
  X -->|Diperbaiki dan diajukan ulang| PIC
  PIC -->|Dikonfirmasi| Q[Verifikasi supervisor]
  P -->|Pengajuan lembur internal| Q
  Q -->|Terverifikasi| R[Keputusan HR]
  R -->|Disetujui| S[Masukkan durasi disetujui ke penggajian]
```

Order yang ditolak memerlukan alasan. Supervisor dapat mengalihkan order sebelum perjalanan dimulai. Perjalanan lanjutan setelah kendaraan rusak menyimpan hubungan ke perjalanan sebelumnya. Pengajuan koreksi dan konflik luring masuk antrean pemeriksaan terpisah.

## Matriks akses

Server memeriksa organisasi, layanan aktif, kewenangan tindakan, dan cakupan data pada setiap permintaan, termasuk unduhan bukti. Akses yang belum ditentukan tidak diberikan otomatis. Hak ekspor diperiksa terpisah sesuai [ADR 0005](adr/0005-akses-dan-periode-laporan.md).

| Peran | Tindakan | Batas |
| --- | --- | --- |
| Super Admin | Mengaktifkan layanan | Organisasi yang dipilih |
| HR | Mengatur penempatan, mutasi, kategori dan kebijakan, memindahkan layanan, mengatur retensi, memutuskan lembur | Organisasi yang dikelola, pengganti operasional bila kedua atasan tidak tersedia, verifikator dan pemberi persetujuan akhir harus berbeda |
| Admin kendaraan | Mengelola kendaraan dan memverifikasi kendaraan sementara | Sesuai izin pengelolaan kendaraan |
| Supervisor penempatan atau pengganti | Memantau tim, mengatur order, menyetujui kendaraan pengganti sementara, meninjau koreksi dan konflik, memverifikasi lembur, menerima SOS | Penempatan yang menjadi tanggung jawabnya |
| Driver | Mencatat kehadiran, merespons order, mencatat perjalanan, mengajukan dan memperbaiki pengajuan lembur, mengajukan koreksi dan mengirim SOS | Data sendiri dan penempatan yang sah |
| Pengguna laporan | Membaca rekap dan mengekspor Excel atau PDF bila diizinkan | Sesuai peran, organisasi dan penempatan |
| PIC Utama | Memantau, mengirim order langsung dan mengonfirmasi atau menolak pengajuan lembur | Hanya penempatan yang menjadi tanggung jawabnya, tanpa akses penggajian |
| PIC Operasional | Memantau dan mengirim order langsung | Hanya penempatan yang menjadi tanggung jawabnya, tanpa konfirmasi lembur atau akses penggajian |
| Viewer klien | Sembunyikan jam masuk dan pulang keseluruhan jika data historis satu periode kerja mencakup beberapa klien. Melihat pengemudi, kendaraan, kehadiran, status dan ringkasan perjalanan | Hanya penempatan sendiri, tanpa foto wajah, identitas penumpang, koordinat terperinci atau penggajian |

## Tahapan teknis dan kriteria penerimaan

| Tahap | Rencana perubahan | Contoh uji penerimaan |
| --- | --- | --- |
| 1. Fondasi | Perluas jenis layanan di app/models/entities.py dan validasi API. Tambahkan migrasi Alembic di migrations/versions, aktivasi organisasi, riwayat bertanggal dan aturan khusus penugasan di app/attendance. | Organisasi tanpa Driver tidak melihat menu dan ditolak API. Perpindahan pukul 00.00 saat shift masih aktif tidak mengubah layanan shift itu atau rekap bulan sebelumnya. |
| 2. Kendaraan dan SIM | Tambahkan daftar kendaraan, riwayat status, verifikasi kendaraan sementara, dokumen SIM dan konfigurasi HR di portal web. | Kendaraan dalam perawatan dan SIM kedaluwarsa menghalangi perjalanan baru. SIM yang habis saat perjalanan berlangsung tetap memungkinkan pencatatan akhir. |
| 3. Kehadiran | Integrasikan beranda dan kehadiran di mobile/lib/features/home dan mobile/lib/features/attendance dengan aturan server. | Uji keempat mode lokasi untuk masuk dan pulang. Mode bebas tetap memerlukan GPS. Kerja tanpa jadwal hanya menghasilkan satu penugasan saat diizinkan. Standby tanpa perjalanan tetap bisa ditutup. |
| 4. Perjalanan | Tambahkan API order, perjalanan, waktu menunggu, titik singgah dan bukti. Cegah dua perjalanan aktif serentak per driver atau kendaraan dalam transaksi server. | Dua permintaan daring bersamaan untuk kendaraan sama hanya menghasilkan satu perjalanan aktif. Tolak foto galeri dan angka akhir lebih rendah. Menunggu tetap memblokir absen pulang. Uji rute pulang-pergi sebagai satu dan dua perjalanan. |
| 5. Pengawasan | Tambahkan monitoring web dan mobile, antrean pemeriksaan serta verifikasi sebelum persetujuan di app/phase6. | Koreksi menyimpan nilai awal. Lembur yang baru diverifikasi belum masuk penggajian. Pengaju tidak bisa menyetujui sendiri. Pergantian hari tidak menggandakan durasi. |
| 6. Luring dan darurat | Integrasikan izin perangkat, antrean terenkripsi, sinkronisasi tahan pengiriman ulang, notifikasi aplikasi, push dan SOS. | Tolak mulai luring tanpa izin berlaku. Pengiriman ulang tidak menggandakan catatan. Bukti dua driver yang bentrok tetap tersimpan. SOS tanpa koneksi tidak ditampilkan sebagai terkirim. |
| 7. Laporan | Tambahkan tujuh laporan, filter, Excel, PDF dan tampilan klien di frontend/src/app/(portal). Gunakan riwayat layanan untuk filter historis. | Pastikan klien A tidak mendapat data klien B melalui daftar, detail, tautan langsung atau ekspor. Periksa total layar terhadap hasil ekspor. |
| 8. Rilis | Uji migrasi, regresi layanan lama, akses lintas organisasi, alur lengkap serta pemulihan di lingkungan terisolasi. | Security, Cleaning, dan Manpower tetap berfungsi. Uji migrasi dengan data sintetis. Aktifkan produksi hanya setelah seluruh alur tervalidasi. |

## Contoh rekonsiliasi jam

Driver masuk 06.00, berkendara 07.00–08.00, menunggu 08.00–11.00, lalu berkendara 11.00–12.00. Driver beristirahat 12.00–13.00 dan pulang 16.00. Sisa waktu di luar perjalanan dan istirahat adalah standby.

| Kehadiran | Mengemudi | Menunggu | Standby | Istirahat | Kerja bersih |
| --- | --- | --- | --- | --- | --- |
| 10 jam | 2 jam | 3 jam | 4 jam | 1 jam | 9 jam |

Jika batas normal fleksibel 8 jam, ada 1 jam kerja tambahan sebelum penerapan ambang dan persetujuan. Jangan menambahkan lagi durasi perjalanan ke total kerja.

## Verifikasi saat implementasi

- Backend hanya boleh diuji dengan DATABASE_URL yang dipastikan menunjuk database uji khusus yang boleh dihapus. Fixture tests/conftest.py menghapus tabel. Mulai dari tests/test_attendance_api.py, tests/test_policy_runtime.py, tests/test_reports_api.py dan tests/test_device_proofs.py, lalu tambah pengujian Driver per tahap.
- Web menggunakan pengujian halaman attendance/live dan reports serta kasus akses dan navigasi Driver. Mobile menggunakan dashboard_screen_test.dart dan pengujian fitur attendance, ditambah simulasi kamera, GPS, koneksi terputus dan pemulihan.
- Sebelum rilis, cocokkan jumlah catatan dan rekap historis sebelum dan sesudah migrasi. Jangan menebak riwayat layanan yang tidak dapat dibuktikan. Siapkan daftar kasus yang perlu diperiksa HR.

## Kontrak backend tahap 1

Migrasi 0072–0074 menambah aktivasi organisasi, layanan saat masuk, aturan lokasi roster dan perpindahan bertanggal. Layanan tetap nonaktif setelah migrasi. Gunakan hanya lingkungan uji sebelum seluruh tahapan rilis selesai. Jangan menjalankan downgrade setelah terjadi transaksi Driver tanpa rencana pemulihan data.

Semua jalur berikut menggunakan awalan `/api/v1`.

| Metode dan jalur | Akses dan perilaku |
| --- | --- |
| GET /driver/organizations/{organization_id} | HR organisasi atau Super Admin membaca status aktivasi. |
| PUT /driver/organizations/{organization_id}/activation | Super Admin mengaktifkan satu organisasi. Pengulangan tidak membuat audit aktivasi kedua. |
| POST /driver/organizations/{organization_id}/transfers | HR organisasi atau Super Admin mengirim employee_ids dan effective_date sesuai zona waktu organisasi. Nilai confirm bawaan false menampilkan jumlah dan ID yang sedang bertugas. Kirim confirm true untuk memvalidasi ulang dan menjadwalkan. |
| PUT /driver/assignments/{assignment_id}/location | HR organisasi atau Super Admin mengatur roster Driver yang belum dimulai. Mode free, pool, combined atau custom. Radius dalam meter opsional. Koordinat wajib hanya untuk custom. |

Gunakan `service_line=driver` saat membuat karyawan baru melalui API karyawan atau membuat pos dan penugasan roster yang sesuai. Perubahan karyawan Manpower harus memakai jalur perpindahan. Riwayat tanpa layanan tersimpan memakai layanan roster yang cocok bila tersedia. Jika tidak tersedia, filter lama mengikuti layanan karyawan sebelum perpindahan tercatat. Ini tidak merekonstruksi perpindahan yang lebih lama.

Layanan Compose `driver-transfers` menjalankan perpindahan setelah API sehat dan mengulang pemeriksaan 60 detik setelah siklus sebelumnya berakhir. Setiap eksekusi memeriksa tanggal efektif, roster aktif, dan catatan masuk yang masih terbuka. Periksa absensi yang lupa ditutup bila perpindahan tetap tertunda. Untuk rincian lihat [panduan uji lokal tahap 2](driver-rilis-lokal.md).

Untuk mode kombinasi, radius berlaku saat masuk. Mode bebas dan pulang pada mode kombinasi tetap memerlukan bukti GPS dan verifikasi wajah. Titik khusus yang dikonfigurasi pada satu penugasan berlaku untuk masuk dan pulang.
