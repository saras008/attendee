# Tiket 10 · Kebijakan retensi per kategori

**Draf 1 untuk persetujuan privasi dan hukum. Aktivasi ditahan.** 31 Desember 2026 · [Tiket 10](../issues/10-privacy.md) · [Keputusan Q182–183](../spec.md) · [Audit](audit-sensitif.md)

## Cara mengambil keputusan

Dasar pada tabel adalah kebutuhan operasional dan keputusan produk. Petugas privasi dan peninjau hukum menentukan dasar pemrosesan yang berlaku per organisasi, yurisdiksi dan kontrak. Angka bertanda usulan adalah bahan keputusan internal. Nilai bawaan kode tidak memberikan persetujuan. Tidak ada perubahan jadwal produksi, penghapusan, izin baru atau pemrosesan data nyata dalam pekerjaan ini.

Gunakan waktu UTC untuk menghitung durasi. Untuk tanggal penutupan bisnis gunakan zona organisasi, lalu catat saat penutupan dalam UTC. Jika beberapa batas berlaku, pilih batas paling awal. Kedaluwarsa menghentikan akses biasa sekalipun pembersihan fisik belum selesai. Terapkan pada salinan kecil, cache, versi objek, tautan unduh, perangkat dan hasil turunan yang masih mengidentifikasi orang. Jangan memperpanjang usia karena unduhan ulang atau perpindahan penyimpanan.

## Daftar keputusan yang diajukan

| Kelas dan tujuan | Waktu mulai dan batas | Penanggung jawab | Pengecualian, tindakan akhir dan bukti |
|---|---|---|---|
| Foto presensi server untuk verifikasi | Sejak diterima, maksimum 61 hari sesuai ADR 0026 atau lebih singkat mengikuti organisasi dan konfigurasi. Q183 membatasi hingga 90 hari. | HR dan pengelola objek | Tutup akses saat kedaluwarsa. Hapus objek, versi dan thumbnail. Tinjauan tertunda tidak memperpanjang. Periksa 404 dan hasil penyisiran objek. |
| Arsip pribadi perangkat untuk kirim ulang | Sejak pemotretan, batas lokal 90 hari presensi dan 30 hari kegiatan lain sesuai ADR 0025. | Pemilik perangkat dan tim mobile | Hapus arsip beserta pratinjau. Uji perangkat luring saat terhubung lagi. Kedaluwarsa antrean pengiriman terpisah. |
| Foto patroli, kebersihan, masalah, perjalanan dan koreksi Driver | Dari kejadian atau pengiriman koreksi. Batas server foto baru 90 hari atau lebih pendek sesuai organisasi dan kategori. | Operasi lokasi dan penyimpanan | Foto historis sebelum kebijakan organisasi perlu inventaris tersendiri. Periksa referensi bersama sebelum penghapusan. Uji akses sesudah batas walaupun pekerjaan tertunda. |
| Pengajuan manual dan lampiran investigasi | Dari pemotretan. Ikuti sisa batas foto asli, lokal dan server, paling lama 90 hari. | HR dan supervisor | Simpan keputusan tanpa gambar jika masih diperlukan. Pisahkan penahanan resmi. Verifikasi tautan lama tidak membuka foto. |
| GPS dan akurasi untuk verifikasi lokasi | Usulan 90 hari dari kejadian, mengikuti nilai awal lokasi kehadiran. | Operasi dan privasi | Kosongkan koordinat dan akurasi, periksa penanda penghapusan. Tinjau GPS di metadata, rute Driver, log, antrean dan watermark secara terpisah. |
| Bingkai wajah dan hasil pemeriksaan keaktifan | Usulan tanpa penyimpanan bingkai mentah setelah verifikasi. Hasil keputusan minimal 90 hari sejak percobaan. | Tim biometrik dan privasi | Jangan lampirkan bingkai ke audit. Uji pembersihan sementara setelah gagal dan berhasil. Aktivasi menunggu tiket 14. |
| Templat biometrik untuk verifikasi | Usulan paling awal antara 90 hari sejak pembuatan, kedaluwarsa templat, berakhirnya tujuan atau pencabutan izin yang relevan. | HR dan tim biometrik | Hentikan penggunaan segera. Periksa penghapusan salinan, termasuk saat fitur mati. Pastikan jalur nonbiometrik tersedia. |
| Profil, kontrak, jabatan, penempatan dan dokumen karyawan | Usulan masa hubungan kerja ditambah 12 bulan untuk profil operasional. Dokumen dengan kewajiban khusus ditahan dari otomatisasi hingga jadwal per jenis disahkan. | HR dan hukum | Cabut akses saat hubungan berakhir. Pisahkan arsip sengketa. Verifikasi tidak ada dokumen tersisa pada indeks pencarian. |
| Jadwal, kehadiran, izin, lembur dan koreksi | Usulan 24 bulan sejak penutupan periode. Bukti foto dan GPS mengikuti batas lebih pendek. | HR dan operasi | Koreksi terbuka mengikuti penahanan resmi. Anonimkan statistik setelah penutupan. Rekonsiliasi jumlah per periode. |
| Payroll dan hasil perhitungan | Usulan 5 tahun sejak akhir tahun buku. Tahan aktivasi sampai Finance dan hukum menentukan kewajiban setempat. | Payroll dan hukum | Tahan hanya periode yang disengketakan. Pisahkan nominal dari laporan umum. Verifikasi penghapusan per edisi dan salinan. |
| Penagihan, kontrak layanan dan faktur | Usulan 5 tahun sejak akhir tahun buku penyelesaian. Periksa kewajiban kontrak dan fiskal secara terpisah. | Finance dan hukum | Tahan hanya tagihan yang diperiksa. Jangan mempertahankan foto selama usia faktur. Periksa akses klien setelah kontrak berakhir. |
| Dokumen Driver, kendaraan, odometer dan SOS | Usulan 90 hari dari penggantian dokumen atau penyelesaian kejadian. Kebijakan per jenis harus disahkan per organisasi. | Pengelola armada dan privasi | SOS terbuka menahan dokumen terkait. Tinjau versi sebelum menjalankan penghapusan dan periksa 404 setelah pelepasan. |
| Audit bisnis, keputusan persetujuan dan keamanan | Usulan 90 hari sejak pencatatan untuk masing-masing kelas. Pisahkan keputusan audit presensi, histori izin dan bukti penghapusan. | Keamanan dan auditor | Tahan rentang insiden resmi. Ekspor metadata minimum ke penyimpanan terbatas. Verifikasi tiap tabel, termasuk critical_approvals. |
| Log teknis dan sinyal risiko APK | Usulan 30 hari sejak kejadian. Kode risiko APK memakai 30 hari. | Operasi platform dan keamanan | Simpan ID korelasi dan hasil saja. Verifikasi penghapusan dari pengumpul log serta replika. |
| Ikatan, sesi, tantangan dan notifikasi | Akhiri akses saat dicabut. Sesi web maksimum 12 jam. Usulan hapus tantangan saat kedaluwarsa, metadata ikatan dan pengiriman 30 hari setelah berakhir. | Keamanan akun | Cabut kredensial lebih dahulu. Pastikan token tidak dapat dipakai ulang. Pertahankan hanya riwayat audit yang disetujui. |
| Ekspor sementara dan ZIP foto | Laporan antrean 24 jam sejak siap. ZIP foto paling awal antara 24 jam dan kedaluwarsa sumber pertama. | Pembuat laporan dan operasi | Hapus berkas, URL dan materi pembuka. Unduhan di luar sistem mengikuti kewajiban penerima. Periksa penolakan unduhan ulang. |
| Unggahan tanpa referensi | Usulan batas tunggu 720 jam sejak unggahan terakhir, sesuai nilai awal teknis. | Pengelola objek | Periksa referensi lagi sebelum hapus. Pertahankan unggahan yang baru terikat atau dikirim ulang. |
| Cadangan foto internal | Batas sumber paling awal atau batas paket, maksimal 90 hari. Bagian siap unduh maksimal 24 jam. | Admin backup berizin | ADR 0027 membatasi unduhan pada pembuat yang masih berwenang. Jangan distribusikan ke klien. Verifikasi bagian dan salinan terenkripsi. |
| Dump PostgreSQL, WAL, replika objek dan konfigurasi | Dump lokal 14 hari sejak dibuat. Usulan 14 hari untuk rantai WAL dan salinan pemulihan, tunduk uji kemampuan pulih. Replika foto mengikuti kedaluwarsa sumber. | DBA dan pengelola pemulihan | Jangan putus rantai pemulihan yang dibutuhkan. Rekonsiliasi salinan setelah pemulihan di lingkungan terisolasi. Hentikan akses sampai data kedaluwarsa dibersihkan. |

## Penahanan resmi dan pemulihan

1. Petugas privasi mencatat nomor kasus, organisasi, kelas, ID terbatas, alasan, dasar pengecualian, pengaju, penyetuju independen, waktu mulai, tanggal tinjau dan akhir. Pemeriksaan operasional biasa tidak cukup. Jangan memperpanjang batas foto secara otomatis.
2. Sebelum pekerjaan berjalan, cocokkan daftar penahanan aktif dan referensi silang. Bila daftar tidak dapat dibaca atau pekerjaan belum mendukung pengecualian, tahan pekerjaan untuk lingkup terdampak dan eskalasikan. Batasi akses investigasi terpisah dari pengguna biasa.
3. Catat keputusan pelepasan oleh petugas berwenang. Hitung ulang dari tanggal asli. Hapus yang sudah jatuh tempo setelah pemeriksaan ulang. Catat jumlah calon, ditahan, berhasil, gagal dan ID korelasi, tanpa mengarsipkan isi bukti.
4. Buat daftar penghapusan yang dapat dipakai ulang sebelum membuka hasil pemulihan. Isolasi hasil restore, terapkan kembali pencabutan akses, penghapusan dan penahanan terbaru, periksa sampel lintas organisasi, lalu minta verifikasi independen. Jangan membuka hasil pemulihan yang gagal rekonsiliasi.

## Kesenjangan dan keputusan manusia

Saat audit 10 belum ada daftar penahanan bersama. [Tiket 11](pembersihan.md) menambahkan filter untuk sebagian pekerjaan dan menjelaskan batasnya. Scrub GPS hanya mencakup kolom tertentu pada catatan dan peristiwa kehadiran. Pembersihan audit umum hanya menyasar AuditLog. Pembersihan templat dilewati saat biometrik mati. Tidak semua jenis arsip memiliki pekerjaan pembersihan. Batas ZIP, umur data sumber, waktu penyimpanan histori dan masa berlaku sesi merupakan empat aturan berbeda. [Tiket 11](../issues/11-prune.md) memerlukan pengujian ulang sebelum penjadwalan.

Untuk setiap baris, rekam keputusan terima, revisi atau tolak, dasar pemrosesan, organisasi, pemilik bernama, pengecualian, bukti uji, masa berlaku dan versi. Tidak ada persetujuan yang diasumsikan.

- [ ] Pemilik proses mengonfirmasi kebutuhan, pemicu dan seluruh lokasi salinan.
- [ ] Petugas privasi memeriksa pemberitahuan, persetujuan, permintaan subjek dan penahanan.
- [ ] Peninjau hukum mengesahkan kewajiban per jenis data dan batas akhir.
- [ ] Keamanan dan DBA membuktikan penghapusan serta uji pemulihan. Otorisasi aktivasi dicatat terpisah.

## Jejak verifikasi

[ADR 0025](../../../docs/adr/0025-watermark-foto-operasional.md) · [ADR 0026](../../../docs/adr/0026-rekap-berfoto-untuk-penagihan.md) · [ADR 0027](../../../docs/adr/0027-cadangan-foto-operasional.md) · [Konfigurasi](../../../app/core/config.py) · [Bukti presensi](../../../app/services/attendance_evidence_service.py) · [Pekerjaan retensi](../../../app/jobs/run_cleanup.py) · [Foto operasional](../../../app/jobs/prune_operational_photos.py) · [Retensi Driver](../../../app/driver/retention.py) · [Dump](../../../app/backups/vault.py) · [Uji batas](../../../tests/test_retention_policy.py)

## Hasil lokal

Salinan kerja 0bab090 dengan perubahan lokal. Verifikasi otomatis oleh Codex, tanpa persetujuan manusia. Dua rangkaian PostGIS sementara lulus dengan 17 dan 7 kasus. Batas hari konfigurasi, penolakan pada detik kedaluwarsa sebelum akses penyimpanan, penolakan lintas organisasi, retensi per kategori, berkas tanpa referensi, GPS, audit, fitur biometrik mati, risiko APK, arsip database dan izin backup foto diuji. [Kasus Driver](../../../tests/test_driver_retention.py) membuktikan dokumen kendaraan tetap ditahan selama SOS terbuka, versi lama ditolak dan dokumen tidak tersedia sesudah penyelesaian serta pembersihan. Itu pengecualian operasional yang diuji, bukan bukti kelulusan seluruh penahanan hukum.

Perintah pengulangan dari root, hanya melalui pembuat database baru.

```sh
scripts/test-isolated.sh tests/test_config.py::test_evidence_retention_uses_organization_policy_when_configured tests/test_config.py::test_evidence_retention_rejects_nonpositive_policy tests/test_retention_jobs.py tests/test_driver_retention.py tests/test_database_backups.py::test_archive_integrity_and_retention tests/test_phase6_api.py::test_phase6_dashboard_permissions_reports_and_evidence tests/test_biometric_feature_flag.py tests/test_sync_media_service.py::test_orphan_cleanup_keeps_referenced_objects_and_supports_dry_run tests/test_sync_media_service.py::test_orphan_cleanup_rechecks_late_references_and_recent_reuploads tests/test_apk_security.py::test_risk_retention
scripts/test-isolated.sh tests/test_retention_policy.py tests/test_photo_backups.py tests/test_photo_proofs.py::test_photo_settings_are_tenant_bound tests/test_photo_proofs.py::test_local_deletion_request_is_owned_and_hr_only
```

Tidak ada migrasi atau UI baru untuk draf kebijakan ini. Tarik draf dan pertahankan penundaan aktivasi jika pemilik atau dasar penyimpanan belum disetujui.
