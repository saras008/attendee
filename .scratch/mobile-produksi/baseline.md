# Audit baseline · Tiket 28

**Keputusan audit — tahan pilot produksi.** Peninjauan statis selesai. Belum ada bukti bahwa kandidat bisa dibuat ulang, menerima perangkat baru di produksi atau menyelesaikan alur luring dan SOS di semua layanan.

[Status 39 tiket dan tes](progress.md) · [Inventaris rute, flag, migrasi dan tes](baseline-inventory.md) · [Peta Q1–81](dependency-map.md) · [Skenario penerimaan](test-matrix.md)

## Revisi dan batas pemeriksaan

Snapshot lokal 31 Desember 2026. Semua baris progres memakai revisi berikut beserta perubahan lokal, termasuk berkas baru.

| Bagian | Identitas |
|---|---|
| Induk, API, web dan skema | 0bab090eacd40dbc9cbf2b33e1fbea9500cbf09c |
| Referensi Git mobile pada induk | e73ff1bea2414a49c88e9c498376e96ec294258c |
| HEAD di direktori mobile | 26d28eaf4cfd5326f8ced25a0e5a58684591d03f |
| Flutter | [pubspec.yaml](../../mobile/pubspec.yaml) 1.0.0+10, [Gradle](../../mobile/android/app/build.gradle.kts) minSdk 24 dan targetSdk 36 |

Working tree induk dan mobile memiliki perubahan lokal. Hash commit saja tidak mereproduksi snapshot. Audit membaca sumber lokal, definisi tes dan panduan. Tidak menjalankan build, tes aplikasi, migrasi, API atau akses database. Tidak membaca konfigurasi rahasia maupun mengirim data eksternal. Ketiadaan di sumber yang ditinjau tidak membuktikan ketiadaan layanan eksternal.

## Temuan yang memengaruhi pilot

### 1. Kandidat rilis belum dapat ditelusuri ke satu revisi · 01, 25, 27, 37

Induk menyimpan mobile sebagai gitlink mode 160000. Tidak ditemukan .gitmodules pada HEAD induk. [CI](../../.github/workflows/ci.yml) melakukan checkout biasa dan menjalankan Flutter di mobile. [Paket instalasi](../../mobile/packages/installation/pubspec.yaml) direferensikan sebagai dependency lokal dan masih untracked dalam repo mobile. Implementasi Kotlin lama ApkEvidence juga ditandai dihapus dari aplikasi dan ada dalam plugin lokal. Verifikasi checkout bersih termasuk plugin sebelum mengandalkan hasil CI. Jangan membuang perubahan lokal untuk menyamakan revisi.

[Script rilis](../../mobile/scripts/build_release.sh) hanya membangun APK ARM64. Periksa AAB, penandatanganan, package ID staging dan kedua opsi perangkat. Uji instalasi lama dengan antrean sebelum pembaruan.

### 2. Login dan registrasi berbeda · 02, 08, 20

[DeviceIdentity](../../mobile/lib/core/device/device_identity.dart) memerlukan opsi kompilasi untuk login bertanda tangan. [Sumber login](../../mobile/lib/features/auth/data/auth_remote_data_source.dart) memilih jalur dari opsi tersebut. Script utama tidak meneruskan DEVICE_PROOFS_ENABLED dan DEVICE_REPLACEMENT_ENABLED. [Pendaftaran](../../app/services/device_proofs.py#L88) dan [penggantian](../../app/services/device_replacements.py#L17) memeriksa lingkungan prod/production secara eksplisit. Jangan menyimpulkan bahwa seluruh login lama gagal. Uji matriks akun lama, migrasi, hilang, penggantian dan pendaftaran terbatas sesuai ADR 0012. Jangan mengubah nama lingkungan sebagai jalan pintas.

### 3. Koneksi putus sejak awal berbeda dari gagal unggah · 03, 05, 31

[Controller](../../mobile/lib/features/attendance/presentation/controllers/attendance_controller.dart#L111) menunggu createSession. [Repository](../../mobile/lib/features/attendance/data/attendance_repository_impl.dart#L52) melakukan POST /attendance/sessions sebelum kamera. Bila jaringan hilang di tahap ini, alur masuk status error. Antrean saat submit memerlukan kegagalan yang dapat dicoba ulang dan izin sesuai kebijakan.

[Server](../../app/attendance/services/session_service.py#L153) menerbitkan grant yang terikat sesi, dengan batas tangkap paling awal di antara kedaluwarsa sesi dan tantangan. TTL bawaan sesi 600 detik. Batas pengiriman hingga 24 jam bukan masa berlaku untuk mulai memotret. Persiapan izin sebelum shift Q13 belum tampak dalam alur utama. Uji T14 dengan izin sah, tanpa izin, setelah reboot dan setelah batas tangkap. Pertahankan jalur darurat sesuai ADR 0010.

### 4. SOS Security dan Driver memerlukan dua pengujian · 03, 07, 36

[Security](../../mobile/lib/features/emergency/data/sos_outbox.dart) memakai antrean operasi terenkripsi dan [layar SOS](../../mobile/lib/features/emergency/presentation/sos_screen.dart#L190) menyatakan tim sudah diberitahu sesudah create berhasil. Bedakan respons server dan konfirmasi operator. [SOS Driver](../../mobile/lib/features/driver/presentation/driver_alerts.dart#L169) memakai POST /driver/sos dan menyatakan tidak ada pengiriman otomatis ketika gagal. Data pending pada layar belum membuktikan ketahanan setelah aplikasi ditutup. [API Guard](../../app/guard/api.py#L681) dan [API Driver](../../app/driver/alerts.py#L37) berbeda. Uji T19 untuk keduanya, termasuk lokasi tanpa kontak, putus jaringan, restart dan penerimaan operator. Jangan lakukan panggilan darurat nyata untuk tes.

### 5. Urutan dan retensi antrean · 03, 07, 09, 30

[Aplikasi aktif](../../mobile/lib/app/app.dart#L33) memicu sinkronisasi saat mulai, resume dan setiap menit. Tidak ditemukan pemicu langsung ketika koneksi kembali. [Worker](../../mobile/lib/core/sync/background_sync.dart#L56) berjalan berkala 15 menit dengan syarat jaringan. Kegagalan operasi yang dilempar ulang dapat menghentikan siklus sebelum absensi. Jika mencapai akhir, hasilnya mengikuti driverDone. [Antrean operasi](../../mobile/lib/core/sync/operation_sync_service.dart#L27) mengurutkan waktu pembuatan sehingga SOS bisa berada di belakang foto. Pengulangan di controller aktif tidak membuktikan isolasi kegagalan di worker.

[Retensi](../../mobile/lib/core/sync/queue_retention.dart) bawaan tujuh hari dipakai saat memuat [absensi](../../mobile/lib/features/attendance/data/attendance_sync_queue.dart#L89) dan [operasi](../../mobile/lib/core/sync/operation_sync_queue.dart#L168). Uji item belum terkirim tepat sebelum dan sesudah batas, arsip terpisah, pemulihan manual serta pergantian akun. [Pemilik antrean](../../mobile/lib/core/sync/queue_owner.dart) menggunakan sub dan binding atau identitas legacy. Buktikan pemisahan organisasi saat grant berubah. Tidak ada bukti kehilangan atau kebocoran aktual dari audit ini.

### 6. Privasi dan isolasi sudah memiliki kontrol parsial · 20, 29

[Runner retensi](../../app/jobs/run_cleanup.py#L27) mencakup foto, GPS, audit, template dan unggahan yatim. [Pembersihan template](../../app/jobs/prune_biometric_templates.py#L12) melewati proses bila fitur biometrik mati, perilaku yang juga dinyatakan di [tes retensi](../../tests/test_retention_jobs.py#L71). Verifikasi penanganan sisa data saat fitur dinonaktifkan, penahanan sah dan hasil job per kelas. Pertahankan syarat [hardening](../../docs/PRODUCTION_HARDENING.md) sampai seluruh siklus dan akurasi disahkan.

[Migrasi 0025](../../migrations/versions/0025_tenant_rls.py) memanggil [kebijakan untuk role reporting](../../app/security/rls.py#L59). Ini memperjelas batas keterangan umum di dokumen konteks. Tidak membuktikan cakupan seluruh tabel baru, role aplikasi atau worker. Uji T18 di PostGIS sekali pakai dengan role yang tepat. Tetap ikuti ADR 0036.

### 7. Ketahanan bukti dan pengukuran · 11, 24, 26, 30, 32

[Rekonsiliasi restore](../../app/backups/reconcile.py#L51) menangani izin luring terpakai dan memicu tinjauan. [Layanan sinkronisasi](../../app/attendance/services/sync_service.py) mengenali duplikasi. Belum terbukti bahwa seluruh transaksi yang telah dikonfirmasi dapat dipulihkan dari sumber independen sesuai ADR 0039. Latih T20 dan cocokkan jumlah serta ID bukti. [Probe beban](../../scripts/load_test.py#L23) mengirim GET setelah login, sehingga belum mengukur transaksi kritis Q61. Belum ada hasil crash, beban, UAT atau RPO/RTO yang dapat disahkan melalui pembacaan sumber.

## Koreksi baseline dan cakupan tambahan

- Q28 — [evaluasi APK](../../app/services/apk_security.py#L68) memeriksa apk_min_version_code. Versi lama memberi risiko tinggi. Mode enforce dapat memblokir operasi selain lost dan status. Belum ditemukan pengalaman pembaruan empat tingkat dengan migrasi antrean. Jangan membuat pemeriksaan minimum kedua tanpa menyelaraskan keduanya.
- Q27 — [panel bukti](../../mobile/lib/features/proof/panel.dart#L187) memperingatkan saat ruang di bawah 100 MiB. Uji terpisah untuk ambang usulan 500 dan 150 MB.
- Q32 dan Q59 — label Laporkan Masalah pada [Cleaning](../../mobile/lib/features/cleaning/presentation/cleaning_issue_screen.dart) mengacu pada temuan operasional. [Pengiriman kebijakan](../../app/attendance/services/policy_notices.py) melalui URL tidak membuktikan integrasi token FCM Android.
- Kontrak — verificationSession di ApiEndpoints tidak memiliki pasangan detail /biometrics/verification-sessions/{id} dalam pemindaian. Tidak ditemukan pemanggil langsung simbol tersebut di mobile/lib. Pembuatan dan verifikasi sesi memiliki rute sendiri. Prioritaskan tes perilaku aktif.
- Cakupan regresi — pertahankan [BKO dan handover](../../mobile/lib/features/roster/data/roster_repository.dart), [buku tamu](../../mobile/test/features/visitors/visitor_log_screen_test.dart), [pengumuman](../../mobile/test/features/announcement_refresh_test.dart), [cuti](../../mobile/test/features/leave/leave_models_test.dart) dan [perjalanan luring](../../mobile/test/features/driver/driver_offline_test.dart) saat mengubah shell dan sesi.

## Cara mengulang audit

1. Bandingkan git rev-parse HEAD, git ls-tree HEAD mobile .gitmodules dan git -C mobile rev-parse HEAD. Catat status lokal kedua direktori dan dependensi yang belum terlacak. Jangan melakukan reset atau checkout pada pekerjaan pengguna.
2. Baca deklarasi GoRoute dan simbol ApiEndpoints. Cocokkan nama dengan referensi langsung di mobile/lib selain berkas definisi. Normalisasikan parameter menjadi {}. Ikuti import dan include_router dari app/api/v1/router.py melalui AST tanpa mengeksekusi kode proyek. Bandingkan path dan pisahkan literal tambahan serta fragmen dinamis.
3. Baca revision dan down_revision dari migrations/versions. Periksa induk, siklus dan kepala. Enumerasi mobile/test/**/*_test.dart serta tes backend terkait. Jangan jalankan fixture di database pengembangan.
4. Periksa setiap rujukan progres, relasi Q dan tiket, flag, risiko serta uji susulan. Saat revisi berubah, buat catatan hasil baru. Pemeriksaan ini tidak menggantikan uji kontrak dan perangkat fisik.

## Urutan sesudah audit

Tiket [08](issues/08-keamanan.md), [25](issues/25-lingkungan.md) dan [29](issues/29-privasi.md) tidak lagi menunggu audit. Mulai dengan memastikan revisi dan lingkungan bisa direproduksi pada 25, kemudian gunakan hasil 08 dan 25 untuk 02. Jalur 29 memasok 05, 11, 30 dan keputusan 34. Pertahankan pembatasan produksi sambil menunggu bukti.
